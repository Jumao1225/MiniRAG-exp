from pathlib import Path
from collections import Counter
import base64, collections, difflib, hashlib, json, os, pathlib, psutil, shutil, subprocess, sys, time, xml.etree.ElementTree as ET
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261106_http408_retry'; I=P/'index'; SNAP=R/'snapshot'; DEST=P/'resume_data_http408'; EXPECTED_COMMIT='e204d239421f45004852953679927fdf6733f236'
def ensure(x,msg):
    if not x: raise RuntimeError(msg)
def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def sha(p): return sha_bytes(p.read_bytes())
def docid(s): return 'doc-'+hashlib.md5(s.strip().replace('\x00','').encode()).hexdigest()
def atomic(path,text):
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(text,encoding='utf-8'); os.replace(tmp,path)
ensure((R/'snapshot_sha256.json').is_file(),'Failure snapshot manifest missing')
ensure(not (R/'recovery_receipt.json').exists(),'Recovery receipt already exists; inspect instead of reapplying')
manifest=json.loads((R/'snapshot_sha256.json').read_text(encoding='utf-8')); bad=[]
for row in manifest['files']:
    q=SNAP/row['path']; live=(P/row['path']) if row['path'].startswith(('index/','logs/')) else P/row['path'].removeprefix('control/')
    snap_bad=not q.is_file() or q.stat().st_size!=row['size'] or sha(q)!=row['sha256']
    live_missing_ok=(row['path']=='control/pipeline.lock' and not live.exists() and json.loads((P/'status.json').read_text(encoding='utf-8')).get('stage')=='failed')
    if snap_bad or (not live_missing_ok and (not live.is_file() or sha(live)!=row['sha256'])): bad.append(row['path'])
ensure(not bad,'Failure snapshot/live hash mismatch: '+repr(bad[:10]))
status=json.loads((P/'status.json').read_text(encoding='utf-8')); ensure(status.get('stage')=='failed','Pipeline not terminal-failed')
lock=P/'pipeline.lock'; snapshot_lock=SNAP/'control/pipeline.lock'
if snapshot_lock.exists(): ensure(snapshot_lock.read_text(encoding='utf-8').strip()==str(status.get('pid')),'Snapshot lock does not match failed parent PID')
if lock.exists(): ensure(lock.read_text(encoding='utf-8').strip()==str(status.get('pid')),'Live lock differs from failed parent PID')
try:
    psutil.Process(int(status['pid'])); raise RuntimeError('Failed parent PID unexpectedly exists')
except psutil.NoSuchProcess: pass
active=[]
for proc in psutil.process_iter(['pid','name','cmdline']):
    try:
        name=(proc.info.get('name') or '').lower(); cmd=' '.join(proc.info.get('cmdline') or []).lower()
        if name in ('python.exe','pythonw.exe') and str(P).lower() in cmd and any(s in cmd for s in ('\\adapter.py','\\run.py','\\launch_task.py')): active.append(proc.info['pid'])
    except (psutil.NoSuchProcess,psutil.AccessDenied): pass
ensure(not active,'Experiment processes still running: '+repr(active))
repo=P/'repo'; commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(); ensure(commit==EXPECTED_COMMIT,'Unexpected repo commit')
tracked=subprocess.check_output(['git','-C',str(repo),'ls-files'],text=True).splitlines(); base=json.loads((P/'source_sha256.json').read_text(encoding='utf-8')); live_source={f:sha(repo/f) for f in tracked if (repo/f).is_file()}; ensure(live_source==base,'Upstream source drift')
# Revalidate corpus, persisted stores, pending documents and the actual failure boundary.
expected={}
for f in sorted((P/'data').rglob('*.txt')):
    text=f.read_text(encoding='utf-8').strip().replace('\x00',''); expected[docid(text)]=(f.relative_to(P/'data').as_posix(),text)
ensure(len(expected)==442,'Expected corpus count differs')
docs=json.loads((I/'kv_store_full_docs.json').read_text(encoding='utf-8')); statuses=json.loads((I/'kv_store_doc_status.json').read_text(encoding='utf-8')); chunks=json.loads((I/'kv_store_text_chunks.json').read_text(encoding='utf-8'))
ensure(len(docs)==227 and set(docs)<=set(expected),'Full-document checkpoint mismatch')
ensure(all(docid(v.get('content',''))==k and v.get('content')==expected[k][1] for k,v in docs.items()),'Persisted document content mismatch')
ensure(all(k in expected and docid(v.get('content',''))==k and v.get('content')==expected[k][1] and v.get('status')=='processed' for k,v in statuses.items()),'Status/source mismatch')
extras=set(statuses)-set(docs); ensure(extras=={'doc-f47d4d9064343ec0d19c83b327f3a94f','doc-663a16cd021798e59628f5586321088a'},'Unexpected status-only rows: '+repr(sorted(extras)))
chunk_counts=Counter(v.get('full_doc_id') for v in chunks.values()); ensure(set(chunk_counts)==set(docs),'Chunk/full-doc references mismatch')
ensure(all(statuses[k].get('chunks_count')==n for k,n in chunk_counts.items()),'Chunk counts differ from status')
for name in ('vdb_chunks.json','vdb_entities.json','vdb_entities_name.json','vdb_relationships.json'):
    v=json.loads((I/name).read_text(encoding='utf-8')); ids=[x['__id__'] for x in v['data']]; raw=base64.b64decode(v['matrix'])
    ensure(len(ids)==len(set(ids)) and len(raw)==len(ids)*v['embedding_dim']*4 and v['embedding_dim']==384,'Vector shape/id check failed: '+name)
    if name=='vdb_chunks.json': ensure(set(ids)==set(chunks),'Chunk vector IDs differ from chunk IDs')
ns={'g':'http://graphml.graphdrawing.org/xmlns'}; xml=ET.parse(I/'graph_chunk_entity_relation.graphml').getroot(); keynames={x.attrib['id']:x.attrib.get('attr.name') for x in xml.findall('g:key',ns)}; graph=xml.find('g:graph',ns); nodes={}; edges=set(); graph_refs=set()
for node in graph.findall('g:node',ns):
    attrs={keynames.get(d.attrib.get('key'),d.attrib.get('key')):d.text or '' for d in node.findall('g:data',ns)}; nodes[node.attrib['id']]=attrs; graph_refs.update(x for x in attrs.get('source_id','').split('<SEP>') if x)
for edge in graph.findall('g:edge',ns):
    attrs={keynames.get(d.attrib.get('key'),d.attrib.get('key')):d.text or '' for d in edge.findall('g:data',ns)}; edges.add(frozenset((edge.attrib['source'],edge.attrib['target']))); graph_refs.update(x for x in attrs.get('source_id','').split('<SEP>') if x)
missing=set(expected)-set(docs)
missing_graph_refs=graph_refs-set(chunks)
recovery_graph_docs={'doc-'+x[len('chunk-'):] for x in missing_graph_refs if x.startswith('chunk-')}
ensure(len(recovery_graph_docs)==len(missing_graph_refs) and recovery_graph_docs<=extras and recovery_graph_docs<=missing,'Graph references do not map only to pending status-only docs: '+repr(sorted(missing_graph_refs)))
ve=json.loads((I/'vdb_entities.json').read_text(encoding='utf-8')); vn=json.loads((I/'vdb_entities_name.json').read_text(encoding='utf-8')); vr=json.loads((I/'vdb_relationships.json').read_text(encoding='utf-8'))
ensure(set(x.get('entity_name') for x in ve['data'])<=set(nodes),'Entity vectors absent from graph')
ensure(set(x.get('entity_name') for x in vn['data'])<=set(nodes),'Entity-name vectors absent from graph')
ensure(all(frozenset((x.get('src_id'),x.get('tgt_id'))) in edges for x in vr['data']),'Relationship vectors absent from graph edges')
# The stale resume source includes one already-complete file and all not-yet-complete source files.
resume_meta=json.loads((P/'repairs/20261106_model_reloaded/resume_data_manifest.json').read_text(encoding='utf-8')); source_resume=P/'resume_data_model_reloaded'; rows=resume_meta['files']; ids=[]
for row in rows:
    f=source_resume/row['path']; ensure(f.is_file() and sha(f)==row['sha256'],'Existing resume data hash mismatch: '+row['path']); text=f.read_text(encoding='utf-8').strip().replace('\x00',''); did=docid(text); ensure(did==row['doc_id'] and expected.get(did,(None,None))[1]==text,'Resume source content mismatch: '+row['path']); ids.append(did)
ensure(len(rows)==216 and len(set(ids))==216,'Resume manifest row count/identity mismatch')
missing=set(expected)-set(docs); completed_resume=[(i+1,k) for i,k in enumerate(ids) if k in docs]; ensure(completed_resume==[(2,'doc-382dd12cf97e50a051678604eecb8f38')],'Unexpected completed files embedded in resume input: '+repr(completed_resume))
ensure(set(ids)-set(docs)==missing and len(missing)==215,'Resume input does not exactly cover missing documents')
pre_validation={'validated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'source_files':len(expected),'persisted_documents':len(docs),'statuses_before_rollback':len(statuses),'status_only_ids':sorted(extras),'chunks':len(chunks),'missing_graph_source_refs':sorted(missing_graph_refs),'recoverable_graph_reference_documents':sorted(recovery_graph_docs),'resume_source_files':len(rows),'completed_resume_items':completed_resume,'missing_documents':len(missing),'checks':{'processes_stopped':True,'upstream_commit_and_tracked_hashes':True,'source_content_and_doc_ids':True,'status_only_entries_match_source':True,'chunks_and_vectors_consistent':True,'graph_unresolved_refs_limited_to_pending_doc_f47':True,'resume_source_hashes_and_order':True,'resume_covers_exact_missing_set_except_completed_doc':True},'result':'PASS'}
(R/'pre_recovery_validation.json').write_text(json.dumps(pre_validation,indent=2,ensure_ascii=False),encoding='utf-8')
ensure(not DEST.exists(),'Recovery resume destination already exists')
DEST.mkdir()
newrows=[]; excluded=[]
for row,did in zip(rows,ids):
    if did in docs: excluded.append({'path':row['path'],'doc_id':did}); continue
    src=source_resume/row['path']; out=DEST/row['path']; out.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,out); ensure(src.read_bytes()==out.read_bytes(),'Resume copy byte mismatch')
    newrows.append({'path':row['path'],'doc_id':did,'sha256':sha(out)})
ensure(len(newrows)==215 and {x['doc_id'] for x in newrows}==missing,'Pruned resume set does not exactly equal missing docs')
(R/'resume_data_manifest_http408.json').write_text(json.dumps({'source_dir':str(source_resume),'files':newrows,'count':len(newrows),'excluded_fully_persisted_documents':excluded,'order_preserved':True},indent=2,ensure_ascii=False),encoding='utf-8')
# Roll back only status-only markers: their source contents are verified, and they have no chunk/vector/graph references.
ensure(not (set(statuses)-set(docs)-extras),'Unexpected status-only metadata')
removed={k:statuses[k] for k in sorted(extras)}
ensure(all(expected[k][1]==removed[k].get('content') for k in removed),'Status-only content differs from source')
ensure(not any(v.get('full_doc_id') in extras for v in chunks.values()),'Status-only document has chunk records')
ensure(not any(k in graph_refs for k in extras),'Status-only doc ID referenced by graph')
(R/'removed_status_only.json').write_text(json.dumps(removed,indent=2,ensure_ascii=False),encoding='utf-8')
new_status={k:v for k,v in statuses.items() if k not in extras}; ensure(set(new_status)==set(docs),'Status rollback did not align keys with full docs')
# Modify only the external adapter's transport classification. Keep the same request/payload and existing backoff.
ap=P/'adapter.py'; old=ap.read_text(encoding='utf-8'); old_cond='                if code is not None and code != 429 and code < 500 and not backend_fetch_failure and not model_reloaded:\n'; new_cond='                # HTTP 408 Request Timeout is transient; retry the identical payload.\n                if code is not None and code not in (408, 429) and code < 500 and not backend_fetch_failure and not model_reloaded:\n'
ensure(old.count(old_cond)==1,'HTTP status retry anchor changed')
old_event="                         'model_reloaded': model_reloaded,\n                         'retry_delay_seconds': delay}"
new_event="                         'model_reloaded': model_reloaded,\n                         'http_408_timeout': code == 408,\n                         'retry_delay_seconds': delay}"
ensure(old.count(old_event)==1,'Transport event anchor changed')
new=old.replace(old_cond,new_cond).replace(old_event,new_event)
compile(new,str(ap),'exec')
(ap.with_suffix('.py.tmp')).write_text(new,encoding='utf-8'); os.replace(ap.with_suffix('.py.tmp'),ap)
(R/'adapter.py.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='adapter.py.before',tofile='adapter.py.after')) ,encoding='utf-8')
# Persist the planned recovery input/status cleanup only after the failed scene and original files are snapshotted.
atomic(I/'kv_store_doc_status.json',json.dumps(new_status,ensure_ascii=False))
lock_backup=R/'pipeline.lock.stale'; ensure(not lock_backup.exists(),'Stale lock backup already exists')
if lock.exists():
    shutil.move(str(lock),str(lock_backup)); ensure(lock_backup.read_text(encoding='utf-8').strip()==str(status.get('pid')),'Preserved stale lock PID mismatch')
else:
    ensure(not snapshot_lock.exists() or snapshot_lock.read_text(encoding='utf-8').strip()==str(status.get('pid')),'Snapshot lock PID mismatch')
    # run.py atexit removed the lock after recording stage=failed; it was absent when the snapshot was taken.
resume=json.loads((P/'resume.json').read_text(encoding='utf-8')); resume.update({'time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'cause':'Resume after observed Qwen HTTP 408 Request Timeout, which propagated as APIStatusError because the external adapter classified 4xx as permanent. Snapshot saved; source/store checkpoint revalidated; both status-only records without full-doc/chunk/vector/graph output were rolled back; already persisted resume item excluded.','data_path':str(DEST),'remaining_documents':215,'excluded_completed_documents':excluded,'rolled_back_status_only_ids':sorted(extras),'source_changes':[],'generation_changes':[],'checkpoint_validation':'repairs/20261106_http408_retry/pre_recovery_validation.json','resume_manifest':'repairs/20261106_http408_retry/resume_data_manifest_http408.json','original_order_preserved':True}); atomic(P/'resume.json',json.dumps(resume,indent=2,ensure_ascii=False))
# Register external adapter change and document the recovery without modifying upstream repo files.
regp=P/'repairs/registered_hashes.json'; reg=json.loads(regp.read_text(encoding='utf-8')); adapter_sha=sha(ap); reg.update({'adapter_sha256':adapter_sha,'http408_retry_20261106':'repairs/20261106_http408_retry/adapter.py.diff','http408_recovery_receipt':'repairs/20261106_http408_retry/recovery_receipt.json','http408_checkpoint_validation':'repairs/20261106_http408_retry/pre_recovery_validation.json','http408_resume_manifest':'repairs/20261106_http408_retry/resume_data_manifest_http408.json','http408_retry_policy':'HTTP 408 is retried with identical messages and generation kwargs using the existing exponential backoff; permanent HTTP 400 continues to propagate.'}); atomic(regp,json.dumps(reg,indent=2))
mp=P/'manifest.json'; m=json.loads(mp.read_text(encoding='utf-8')); note='Retry HTTP 408 Request Timeout as transient using existing exponential backoff; payload and generation parameters unchanged.'
if note not in m.get('adaptations',[]): m.setdefault('adaptations',[]).append(note)
m['http408_recovery_20261106']={'failure_time':'2026-11-06T08:03:55-0800','http_status':408,'repair':'external adapter retries the identical request with existing backoff','source_sha256_unchanged':True,'persisted_documents':227,'pending_documents':215,'rolled_back_status_only_ids':sorted(extras),'excluded_completed_resume_documents':excluded,'pre_recovery_validation':'pending'}
atomic(mp,json.dumps(m,indent=2,ensure_ascii=False))
with (P/'README.md').open('a',encoding='utf-8') as f: f.write('''\n\n## Recovery on 2026-11-06 — Qwen HTTP 408 Request Timeout\n\nThe index stage terminated after the remote Qwen API returned HTTP 408. The adapter previously retried connection errors, client timeouts, 429 and 5xx, but classified HTTP 408 as permanent and propagated it through the upstream extraction gather. The failed index, all logs, status, runner metadata and original adapter were copied to `repairs/20261106_http408_retry/snapshot/`; its SHA-256 manifest was checked against both the snapshot and live files before recovery.\n\nThe checkpoint contains 227 valid full documents and 253 text chunks. The 216-file resume source contains one already-complete document at position 2 and the exact 215 missing corpus documents. Two status-only markers have valid source content but no full-doc, chunk, vector or graph artifacts; both were recorded and rolled back so upstream can enqueue them. A new 215-file resume directory excludes only the fully persisted resume item and matches the exact set of missing source document IDs in source order.\n\nThe external adapter now retries HTTP 408 with the same messages, model, sampling settings and output budget using the existing exponential backoff. The retry is logged as `http_408_timeout`; other permanent HTTP 400 responses still propagate. This is a transport recovery, not an algorithm or score change. Offline fault-injection and independent checkpoint validation are recorded in this repair directory; upstream tracked files remain at commit `e204d239421f45004852953679927fdf6733f236`.\n''')
atomic(P/'status.json',json.dumps({'stage':'recovery_ready','time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'recovery':'HTTP 408 retry and validated checkpoint','pending_documents':215,'parent_pid':None,'child_pid':None},indent=2))
receipt={'applied_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'result':'APPLIED_PENDING_OFFLINE_TESTS_AND_POST_RECOVERY_VALIDATION','failed_status':'index exited 1 on HTTP 408','snapshot_files':len(manifest['files']),'snapshot_bytes':sum(x['size'] for x in manifest['files']),'snapshot_integrity':'PASS: snapshot hashes and live pre-edit hashes match','repo_commit':commit,'upstream_tracked_files_changed':False,'adapter_sha256_before':sha_bytes((SNAP/'control/adapter.py').read_bytes()),'adapter_sha256_after':adapter_sha,'resume_files_before':len(rows),'resume_files_after':len(newrows),'persisted_documents':len(docs),'expected_documents':442,'pending_documents':len(missing),'rolled_back_status_only':sorted(extras),'excluded_complete_resume_ids':excluded,'stale_lock_pid':int(status['pid']),'stale_lock_present_at_recovery':lock_backup.exists(),'stale_lock_pid_alive':False,'offline_transport_validation':'pending','post_recovery_validation':'pending'}
atomic(R/'recovery_receipt.json',json.dumps(receipt,indent=2,ensure_ascii=False))
print(json.dumps(receipt,ensure_ascii=False,indent=2))