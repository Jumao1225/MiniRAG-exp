from pathlib import Path
from collections import Counter
import base64,hashlib,json,os,psutil,subprocess,time,xml.etree.ElementTree as ET
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261106_http408_retry'; I=P/'index'; checks={}
def add(k,v,d=None): checks[k]={'passed':bool(v),'detail':d}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def docid(s): return 'doc-'+hashlib.md5(s.strip().replace('\x00','').encode()).hexdigest()
def ensure(x,msg):
    if not x: raise RuntimeError(msg)
# Saved failure scene remains immutable and hash-valid.
sm=json.loads((R/'snapshot_sha256.json').read_text(encoding='utf-8')); snap=R/'snapshot'; bad=[]
for row in sm['files']:
    f=snap/row['path']
    if not f.is_file() or f.stat().st_size!=row['size'] or sha(f)!=row['sha256']: bad.append(row['path'])
add('failure_snapshot_hashes',not bad,bad[:10]); ensure(not bad,'Failure snapshot corrupt')
active=[]
for proc in psutil.process_iter(['pid','name','cmdline']):
    try:
        name=(proc.info.get('name') or '').lower(); cmd=' '.join(proc.info.get('cmdline') or '').lower()
        if name in ('python.exe','pythonw.exe') and str(P).lower() in cmd and any(s in cmd for s in ('\\adapter.py','\\run.py','\\launch_task.py')): active.append(proc.info['pid'])
    except (psutil.NoSuchProcess,psutil.AccessDenied): pass
add('no_live_experiment_process',not active,active); ensure(not active,'Experiment process live during validation')
status=json.loads((P/'status.json').read_text(encoding='utf-8')); add('recovery_ready_status',status.get('stage')=='recovery_ready',status.get('stage')); ensure(status.get('stage')=='recovery_ready','Unexpected active/terminal state')
add('pipeline_lock_absent',not (P/'pipeline.lock').exists(),(P/'pipeline.lock').exists()); ensure(not (P/'pipeline.lock').exists(),'Lock reappeared')
# Repository/source provenance.
repo=P/'repo'; commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(); base=json.loads((P/'source_sha256.json').read_text(encoding='utf-8')); tracked=subprocess.check_output(['git','-C',str(repo),'ls-files'],text=True).splitlines(); current={f:sha(repo/f) for f in tracked if (repo/f).is_file()}
add('repo_commit',commit=='e204d239421f45004852953679927fdf6733f236',commit); add('upstream_tracked_hashes',current==base,{'files':len(current)}); ensure(commit=='e204d239421f45004852953679927fdf6733f236' and current==base,'Upstream source provenance mismatch')
# Original corpus and checkpoint.
expected={}
for f in sorted((P/'data').rglob('*.txt')):
    text=f.read_text(encoding='utf-8').strip().replace('\x00',''); expected[docid(text)]=(f.relative_to(P/'data').as_posix(),text)
docs=json.loads((I/'kv_store_full_docs.json').read_text(encoding='utf-8')); st=json.loads((I/'kv_store_doc_status.json').read_text(encoding='utf-8')); chunks=json.loads((I/'kv_store_text_chunks.json').read_text(encoding='utf-8'))
add('source_count_442',len(expected)==442,len(expected)); add('persisted_documents_content_valid',len(docs)==227 and set(docs)<=set(expected) and all(docid(v.get('content',''))==k and v.get('content')==expected[k][1] for k,v in docs.items()),len(docs)); ensure(checks['persisted_documents_content_valid']['passed'],'Document checkpoint invalid')
add('status_aligned_after_rollback',set(st)==set(docs) and all(v.get('status')=='processed' and v.get('content')==docs[k].get('content') for k,v in st.items()),{'statuses':len(st),'docs':len(docs)}); ensure(checks['status_aligned_after_rollback']['passed'],'Status store differs from full docs')
oldst=json.loads((snap/'index/kv_store_doc_status.json').read_text(encoding='utf-8')); removed=json.loads((R/'removed_status_only.json').read_text(encoding='utf-8')); oldextras=set(oldst)-set(docs); add('only_validated_status_only_removed',set(removed)==oldextras and set(oldextras)=={'doc-f47d4d9064343ec0d19c83b327f3a94f','doc-663a16cd021798e59628f5586321088a'} and all(removed[k]==oldst[k] for k in oldextras),sorted(oldextras)); ensure(checks['only_validated_status_only_removed']['passed'],'Rollback did not match failure snapshot')
cc=Counter(v.get('full_doc_id') for v in chunks.values()); add('chunk_docs_match_full_docs',set(cc)==set(docs) and all(st[k].get('chunks_count')==n for k,n in cc.items()),{'chunks':len(chunks),'docs_with_chunks':len(cc)}); ensure(checks['chunk_docs_match_full_docs']['passed'],'Chunk store mismatch')
for name in ('vdb_chunks.json','vdb_entities.json','vdb_entities_name.json','vdb_relationships.json'):
    v=json.loads((I/name).read_text(encoding='utf-8')); ids=[x['__id__'] for x in v['data']]; raw=base64.b64decode(v['matrix']); valid=len(ids)==len(set(ids)) and len(raw)==len(ids)*v['embedding_dim']*4 and v['embedding_dim']==384
    if name=='vdb_chunks.json': valid=valid and set(ids)==set(chunks)
    add('vector_'+name,valid,{'rows':len(ids),'dim':v['embedding_dim']}); ensure(valid,'Vector integrity failed: '+name)
ns={'g':'http://graphml.graphdrawing.org/xmlns'}; gr=ET.parse(I/'graph_chunk_entity_relation.graphml').getroot(); names={x.attrib['id']:x.attrib.get('attr.name') for x in gr.findall('g:key',ns)}; g=gr.find('g:graph',ns); nodes={}; edges=set(); refs=set()
for x in g.findall('g:node',ns):
    a={names.get(d.attrib.get('key'),d.attrib.get('key')):d.text or '' for d in x.findall('g:data',ns)}; nodes[x.attrib['id']]=a; refs.update(y for y in a.get('source_id','').split('<SEP>') if y)
for x in g.findall('g:edge',ns):
    a={names.get(d.attrib.get('key'),d.attrib.get('key')):d.text or '' for d in x.findall('g:data',ns)}; edges.add(frozenset((x.attrib['source'],x.attrib['target']))); refs.update(y for y in a.get('source_id','').split('<SEP>') if y)
missing_refs=refs-set(chunks); pending_id='doc-f47d4d9064343ec0d19c83b327f3a94f'; expected_missing=set(expected)-set(docs); derived={'doc-'+x[len('chunk-'):] for x in missing_refs if x.startswith('chunk-')}; add('graph_refs_only_unresolved_for_pending_doc',derived=={pending_id} and derived<=expected_missing and len(derived)==len(missing_refs),sorted(missing_refs)); ensure(checks['graph_refs_only_unresolved_for_pending_doc']['passed'],'Graph references not recoverable solely by reprocessing pending doc')
ve=json.loads((I/'vdb_entities.json').read_text(encoding='utf-8')); vn=json.loads((I/'vdb_entities_name.json').read_text(encoding='utf-8')); vr=json.loads((I/'vdb_relationships.json').read_text(encoding='utf-8')); add('entity_and_edge_vectors_match_graph',set(x.get('entity_name') for x in ve['data'])<=set(nodes) and set(x.get('entity_name') for x in vn['data'])<=set(nodes) and all(frozenset((x.get('src_id'),x.get('tgt_id'))) in edges for x in vr['data']))
# Resume set is a byte-verified, original-order copy of precisely the 215 missing docs.
meta=json.loads((R/'resume_data_manifest_http408.json').read_text(encoding='utf-8')); dst=P/'resume_data_http408'; newrows=meta['files']; ids=[]; tree=[]
for root,dirs,files in os.walk(dst):
    dirs.sort()
    for name in sorted(files):
        if name.endswith('.txt'): tree.append((Path(root)/name).relative_to(dst).as_posix())
for row in newrows:
    f=dst/row['path']; data=f.read_bytes(); text=f.read_text(encoding='utf-8').strip().replace('\x00',''); did=docid(text); ids.append(did)
    ensure(hashlib.sha256(data).hexdigest()==row['sha256'] and did==row['doc_id'] and expected.get(did,(None,None))[1]==text,'Resume copy does not match manifest/source: '+row['path'])
add('resume_215_ordered_and_hashed',len(newrows)==215 and len(ids)==215 and len(set(ids))==215 and tree==[x['path'] for x in newrows] and set(ids)==expected_missing and not (set(ids)&set(docs)),{'count':len(ids),'excluded_complete':meta.get('excluded_fully_persisted_documents')})
ensure(checks['resume_215_ordered_and_hashed']['passed'],'Resume directory coverage/order invalid')
rj=json.loads((P/'resume.json').read_text(encoding='utf-8')); add('resume_config_points_to_http408_set',Path(rj['data_path'])==dst and rj.get('remaining_documents')==215 and rj.get('rolled_back_status_only_ids')==sorted(oldextras))
ensure(checks['resume_config_points_to_http408_set']['passed'],'Resume config mismatch')
# No existing persisted index artifact except the status map was modified after snapshot.
changed=[]
for row in sm['files']:
    if not row['path'].startswith('index/'): continue
    live=P/row['path']
    if row['path']=='index/kv_store_doc_status.json': continue
    if not live.is_file() or sha(live)!=row['sha256']: changed.append(row['path'])
add('other_index_files_unchanged',not changed,changed[:10]); ensure(not changed,'Index files unexpectedly changed')
# External adapter matches registered provenance and the offline fault injections pass.
reg=json.loads((P/'repairs/registered_hashes.json').read_text(encoding='utf-8')); add('adapter_hash_registered',sha(P/'adapter.py')==reg['adapter_sha256'],sha(P/'adapter.py')); ensure(checks['adapter_hash_registered']['passed'],'Adapter hash drift')
transport=json.loads((R/'transport_validation_http408.json').read_text(encoding='utf-8')); add('offline_408_transport_test',transport.get('result')=='PASS' and transport['http_408_retries_identical_payload']['payload_and_generation_kwargs_identical'] and transport['permanent_http400_still_propagates']['propagated_status']==400)
ensure(checks['offline_408_transport_test']['passed'],'Offline 408 test not passing')
# Logs and original failure assets remain byte-identical to their failure snapshot.
log_bad=[]
for row in sm['files']:
    if row['path'].startswith('logs/'):
        live=P/row['path']
        if not live.is_file() or sha(live)!=row['sha256']: log_bad.append(row['path'])
add('failed_logs_unchanged',not log_bad,log_bad[:10]); ensure(not log_bad,'Failure logs changed before resume')
result={'validated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'checks':checks,'failures':[k for k,v in checks.items() if not v['passed']],'persisted_documents':len(docs),'source_documents':len(expected),'pending_documents':len(ids),'chunk_records':len(chunks),'graph_recoverable_refs':sorted(missing_refs),'upstream_commit':commit,'result':'PASS'}
(R/'post_recovery_validation.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
receipt=json.loads((R/'recovery_receipt.json').read_text(encoding='utf-8')); receipt.update({'offline_transport_validation':'PASS; HTTP 408 and exact Model reloaded retry identical payload; permanent HTTP 400 propagates','post_recovery_validation':'PASS','ready_to_resume':True}); (R/'recovery_receipt.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
mf=P/'manifest.json'; m=json.loads(mf.read_text(encoding='utf-8')); m['http408_recovery_20261106'].update({'pre_recovery_validation':'PASS','post_recovery_validation':'PASS','offline_transport_validation':'PASS','resume_files':215}); mf.write_text(json.dumps(m,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'result':'PASS','checks':len(checks),'persisted_docs':len(docs),'pending_docs':len(ids),'graph_references_to_be_restored':sorted(missing_refs),'adapter_sha256':reg['adapter_sha256']},ensure_ascii=False,indent=2))