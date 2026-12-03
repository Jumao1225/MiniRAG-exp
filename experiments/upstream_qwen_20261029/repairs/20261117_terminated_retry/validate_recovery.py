from pathlib import Path
from collections import Counter
import base64,hashlib,json,os,subprocess,time,xml.etree.ElementTree as ET
import psutil
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261117_terminated_retry'; I=P/'index'; checks={}
def record(k,ok,detail=None): checks[k]={'passed':bool(ok),'detail':detail}
def require(k,ok,detail=None):
 record(k,ok,detail)
 if not ok: raise RuntimeError(f'{k} failed: {detail}')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def docid(s):return 'doc-'+hashlib.md5(s.strip().replace('\x00','').encode()).hexdigest()
# Provenance, dead-process check, immutable failed scene.
status=json.loads((P/'status.json').read_text(encoding='utf-8')); require('recovery_ready_status',status.get('stage')=='recovery_ready',status.get('stage'))
require('pipeline_lock_absent',not (P/'pipeline.lock').exists())
active=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  n=(p.info.get('name') or '').lower(); c=' '.join(p.info.get('cmdline') or []).lower()
  if n in ('python.exe','pythonw.exe') and str(P).lower() in c and any(x in c for x in ('\\adapter.py','\\run.py','\\launch_task.py')):active.append(p.info['pid'])
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
require('no_live_experiment_process',not active,active)
sm=json.loads((R/'snapshot_sha256.json').read_text(encoding='utf-8')); bad=[]
for row in sm['files']:
 f=R/'snapshot'/row['path']
 if not f.is_file() or f.stat().st_size!=row['size'] or sha(f)!=row['sha256']:bad.append(row['path'])
require('failed_snapshot_integrity',not bad,bad[:10])
repo=P/'repo'; commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(); base=json.loads((P/'source_sha256.json').read_text(encoding='utf-8')); tracked=subprocess.check_output(['git','-C',str(repo),'ls-files'],text=True).splitlines(); current={f:sha(repo/f) for f in tracked if (repo/f).is_file()}
require('upstream_commit',commit=='e204d239421f45004852953679927fdf6733f236',commit); require('upstream_tracked_hashes',current==base,len(current))
# Check preserved, non-score-driven external adapter change and recorded receipts.
reg=json.loads((P/'repairs/registered_hashes.json').read_text(encoding='utf-8')); adapter_sha=sha(P/'adapter.py'); require('adapter_hash_registered',adapter_sha==reg.get('adapter_sha256'),adapter_sha)
for key in ('terminated_retry_20261117','terminated_recovery_receipt','terminated_checkpoint_validation','terminated_resume_manifest','terminated_transport_validation','terminated_retry_policy'):
 require('registration_'+key,key in reg,reg.get(key))
trans=json.loads((R/'transport_validation_terminated.json').read_text(encoding='utf-8')); require('offline_transport_regressions',trans.get('result')=='PASS' and trans['terminated_exact_400_retry']['payload_and_generation_kwargs_identical'] and trans['unrelated_400_propagates']['propagated_status']==400 and trans['non_error_terminated_text_propagates']['propagated_status']==400 and trans['existing_http408_retry']['event']['http_408_timeout'] and trans['existing_model_reloaded_retry']['event']['model_reloaded'] and trans['existing_backend_fetch_retry']['event']['backend_fetch_failure'],trans.get('result'))
require('adapter_diff_exists',(R/'adapter.py.diff').is_file() and (R/'adapter.py.diff').stat().st_size>0)
manifest=json.loads((P/'manifest.json').read_text(encoding='utf-8')); rec=manifest.get('terminated_recovery_20261117',{}); require('manifest_recovery_registered',rec.get('transport_validation')=='PASS' and rec.get('source_sha256_unchanged') is True,rec)
# Exact corpus and persisted checkpoint.
expected={}
for f in sorted((P/'data').rglob('*.txt')):
 t=f.read_text(encoding='utf-8').strip().replace('\x00',''); expected[docid(t)]=(f.relative_to(P/'data').as_posix(),t)
require('original_corpus_count',len(expected)==442,len(expected))
docs=json.loads((I/'kv_store_full_docs.json').read_text(encoding='utf-8')); st=json.loads((I/'kv_store_doc_status.json').read_text(encoding='utf-8')); chunks=json.loads((I/'kv_store_text_chunks.json').read_text(encoding='utf-8'))
require('persisted_docs_content',len(docs)==341 and set(docs)<=set(expected) and all(docid(v.get('content',''))==k and v.get('content')==expected[k][1] for k,v in docs.items()),len(docs))
require('status_matches_full_docs',set(st)==set(docs) and all(st[k].get('status')=='processed' and st[k].get('content')==docs[k].get('content') for k in st),len(st))
missing=set(expected)-set(docs); require('pending_docs_count',len(missing)==101,len(missing))
cc=Counter(v.get('full_doc_id') for v in chunks.values()); require('chunk_checkpoint',set(cc)==set(docs) and all(st[k].get('chunks_count')==n for k,n in cc.items()),{'chunks':len(chunks),'docs':len(docs)})
# Input manifests, file bytes, source hashes and exact missing-set coverage.
rm=json.loads((R/'resume_data_manifest_terminated.json').read_text(encoding='utf-8')); dest=P/'resume_data_terminated'; rows=rm['files']; ids=[]; paths=[]
for row in rows:
 f=dest/row['path']; data=f.read_bytes(); t=f.read_text(encoding='utf-8').strip().replace('\x00',''); d=docid(t); ids.append(d);paths.append(row['path'])
 require('resume_file_'+str(len(ids)),hashlib.sha256(data).hexdigest()==row['sha256'] and d==row['doc_id'] and expected.get(d,(None,None))[1]==t,row['path'])
require('resume_exact_missing_set',len(rows)==101 and set(ids)==missing and len(set(ids))==101,{'rows':len(rows),'missing':len(missing)})
# Vector dimensionality and IDs.
vec={}
for name in ('vdb_chunks.json','vdb_entities.json','vdb_entities_name.json','vdb_relationships.json'):
 v=json.loads((I/name).read_text(encoding='utf-8')); vi=[x['__id__'] for x in v['data']]; raw=base64.b64decode(v['matrix']); ok=len(vi)==len(set(vi)) and v['embedding_dim']==384 and len(raw)==len(vi)*384*4
 if name=='vdb_chunks.json':ok=ok and set(vi)==set(chunks)
 require('vector_'+name,ok,{'rows':len(vi),'dim':v['embedding_dim']});vec[name]={'rows':len(vi),'dimension':v['embedding_dim']}
# Graph refs for incomplete preexisting doc are limited to the pending missing set.
ns={'g':'http://graphml.graphdrawing.org/xmlns'};root=ET.parse(I/'graph_chunk_entity_relation.graphml').getroot();names={x.attrib['id']:x.attrib.get('attr.name') for x in root.findall('g:key',ns)};graph=root.find('g:graph',ns);refs=set()
for x in list(graph.findall('g:node',ns))+list(graph.findall('g:edge',ns)):
 for y in x.findall('g:data',ns):
  if names.get(y.attrib.get('key'),y.attrib.get('key'))=='source_id':refs.update(z for z in (y.text or '').split('<SEP>') if z)
missrefs=refs-set(chunks); unresolved={'doc-'+x[len('chunk-'):] for x in missrefs if x.startswith('chunk-')}; require('graph_unresolved_refs_are_pending_docs',unresolved<=missing and all(x.startswith('chunk-') for x in missrefs),sorted(unresolved))
# Preserve complete failure scene and ensure no live output has overwritten failure logs.
log_bad=[]
for row in sm['files']:
 if row['path'].startswith('logs/'):
  if row['path']=='logs/healthcheck_history.jsonl': continue  # expected append-only supervision receipt after snapshot
  live=P/row['path']
  if not live.is_file() or live.stat().st_size!=row['size'] or sha(live)!=row['sha256']:log_bad.append(row['path'])
require('failure_logs_still_preserved',not log_bad,log_bad[:5])
result={'validated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'result':'PASS','checks':checks,'failed_checks':[k for k,v in checks.items() if not v['passed']],'repo_commit':commit,'source_file_count':len(current),'persisted_documents':len(docs),'missing_documents':len(missing),'chunks':len(chunks),'vector_stores':vec,'unresolved_graph_documents':sorted(unresolved),'adapter_sha256':adapter_sha,'snapshot_files':sm['file_count'],'snapshot_bytes':sm['total_bytes']}
(R/'post_recovery_validation.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8'); receipt=json.loads((R/'recovery_receipt.json').read_text(encoding='utf-8'));receipt.update({'post_recovery_validation':'PASS','ready_to_resume':True,'post_recovery_validation_path':'repairs/20261117_terminated_retry/post_recovery_validation.json'});(R/'recovery_receipt.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'result':result['result'],'checks':len(checks),'persisted_documents':len(docs),'pending_documents':len(missing),'snapshot_files':sm['file_count'],'source_commit':commit,'adapter_hash_registered':True},indent=2,ensure_ascii=False))
