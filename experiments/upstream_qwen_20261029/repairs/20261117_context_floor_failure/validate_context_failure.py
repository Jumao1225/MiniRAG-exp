from pathlib import Path
from collections import Counter
import base64,hashlib,json,subprocess,time,xml.etree.ElementTree as ET
import psutil
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029');R=P/'repairs/20261117_context_floor_failure';I=P/'index';checks={}
def chk(k,ok,d=None):
 checks[k]={'passed':bool(ok),'detail':d}
 if not ok:raise RuntimeError(f'{k} failed: {d}')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def did(s):return 'doc-'+hashlib.md5(s.strip().replace('\x00','').encode()).hexdigest()
# Confirm the captured failure copy and current failure artifacts are intact.
sm=json.loads((R/'snapshot_sha256.json').read_text(encoding='utf-8'));bad=[]
for row in sm['files']:
 s=R/'snapshot'/row['path']; live=P/row['path']
 if not s.is_file() or s.stat().st_size!=row['size'] or sha(s)!=row['sha256']:bad.append('snapshot/'+row['path'])
 if row['path']!='logs/healthcheck_history.jsonl' and (not live.is_file() or live.stat().st_size!=row['size'] or sha(live)!=row['sha256']):bad.append('live/'+row['path'])
chk('failure_snapshot_and_live_scene',not bad,bad[:8])
status=json.loads((P/'status.json').read_text(encoding='utf-8'));chk('terminal_failure_status',status.get('stage')=='failed',status)
chk('pipeline_lock_absent',not (P/'pipeline.lock').exists())
active=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  n=(p.info.get('name') or '').lower();c=' '.join(p.info.get('cmdline') or []).lower()
  if n in ('python.exe','pythonw.exe') and str(P).lower() in c and any(x in c for x in ('\\adapter.py','\\run.py','\\launch_task.py')):active.append(p.info['pid'])
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
chk('no_live_experiment_process',not active,active)
# Validate precise error and the recorded output-cap recovery floor without printing user/model contents.
idx=(P/'logs/index.log').read_text(encoding='utf-8',errors='replace')[-50000:].lower();chk('observed_context_overflow', 'context size has been exceeded' in idx and "{'error': 'engine protocol predict stream returned an error" in idx, 'index.log tail')
cp=R/'snapshot/logs/context_recovery.jsonl'; tail=[]
with cp.open('rb') as f:
 f.seek(max(0,cp.stat().st_size-8*1024*1024))
 for line in f.read().decode('utf-8',errors='replace').splitlines():
  try:
   x=json.loads(line)
   if x.get('stage')=='index':tail.append(x)
  except:pass
chk('context_recovery_reached_floor',any(x.get('max_tokens')==16 for x in tail),len(tail))
# Verify provenance and indexed checkpoint.
repo=P/'repo';commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip();base=json.loads((P/'source_sha256.json').read_text(encoding='utf-8'));tracked=subprocess.check_output(['git','-C',str(repo),'ls-files'],text=True).splitlines();current={p:sha(repo/p) for p in tracked if (repo/p).is_file()}
chk('upstream_commit',commit=='e204d239421f45004852953679927fdf6733f236',commit);chk('upstream_source_hashes',current==base,len(current))
expected={}
for f in sorted((P/'data').rglob('*.txt')):
 t=f.read_text(encoding='utf-8').strip().replace('\x00','');expected[did(t)]=(f.relative_to(P/'data').as_posix(),t)
docs=json.loads((I/'kv_store_full_docs.json').read_text(encoding='utf-8'));st=json.loads((I/'kv_store_doc_status.json').read_text(encoding='utf-8'));chunks=json.loads((I/'kv_store_text_chunks.json').read_text(encoding='utf-8'));extras=set(st)-set(docs)
chk('source_corpus_442',len(expected)==442,len(expected));chk('persisted_docs_valid',len(docs)==341 and all(k in expected and did(v.get('content',''))==k and v.get('content')==expected[k][1] for k,v in docs.items()),len(docs));chk('one_status_only_boundary',len(extras)==1 and len(st)==342,sorted(extras))
chk('status_only_content_matches_source',all(k in expected and st[k].get('content')==expected[k][1] and st[k].get('status')=='processed' for k in extras),sorted(extras))
cc=Counter(v.get('full_doc_id') for v in chunks.values());chk('chunk_doc_links',set(cc)==set(docs) and all(st[k].get('chunks_count')==n for k,n in cc.items()),{'chunks':len(chunks),'docs':len(docs)})
chk('no_chunks_for_status_only',not any(v.get('full_doc_id') in extras for v in chunks.values()))
vec={}
for n in ('vdb_chunks.json','vdb_entities.json','vdb_entities_name.json','vdb_relationships.json'):
 v=json.loads((I/n).read_text(encoding='utf-8'));ids=[r['__id__'] for r in v['data']];raw=base64.b64decode(v['matrix']);ok=len(ids)==len(set(ids)) and v['embedding_dim']==384 and len(raw)==len(ids)*384*4
 if n=='vdb_chunks.json':ok=ok and set(ids)==set(chunks)
 chk('vector_'+n,ok,{'rows':len(ids),'dim':v['embedding_dim']});vec[n]=len(ids)
# One graph unresolved source is tied to the pending status-only doc; reprocessing its source restores it.
ns={'g':'http://graphml.graphdrawing.org/xmlns'};root=ET.parse(I/'graph_chunk_entity_relation.graphml').getroot();names={x.attrib['id']:x.attrib.get('attr.name') for x in root.findall('g:key',ns)};g=root.find('g:graph',ns);refs=set()
for z in list(g.findall('g:node',ns))+list(g.findall('g:edge',ns)):
 for y in z.findall('g:data',ns):
  if names.get(y.attrib.get('key'),y.attrib.get('key'))=='source_id':refs.update(a for a in (y.text or '').split('<SEP>') if a)
missrefs=refs-set(chunks);unresolved={'doc-'+x[len('chunk-'):] for x in missrefs if x.startswith('chunk-')};chk('graph_missing_refs_only_pending_boundary',unresolved==extras,sorted(unresolved))
# Resume set remains the exact 101 missing original files, in manifest order, after the failed first request.
rmeta=json.loads((P/'repairs/20261117_terminated_retry/resume_data_manifest_terminated.json').read_text(encoding='utf-8'));rd=P/'resume_data_terminated';rows=rmeta['files'];ids=[]
for row in rows:
 f=rd/row['path'];t=f.read_text(encoding='utf-8').strip().replace('\x00','');d=did(t);ids.append(d);chk('resume_'+str(len(ids)),f.is_file() and sha(f)==row['sha256'] and d==row['doc_id'] and expected.get(d,(None,None))[1]==t,row['path'])
chk('resume_exact_missing_101',len(rows)==101 and set(ids)==(set(expected)-set(docs)) and len(set(ids))==101,{'rows':len(rows),'unique':len(set(ids))})
result={'validated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'result':'PASS','checks':checks,'failed_checks':[k for k,v in checks.items() if not v['passed']],'error':'HTTP400 nested context-size exceeded after max_tokens ladder reached 16','persisted_documents':len(docs),'status_only_ids':sorted(extras),'pending_documents':len(ids),'chunks':len(chunks),'vector_rows':vec,'unresolved_graph_docs':sorted(unresolved),'upstream_commit':commit,'upstream_tracked_source_unchanged':True,'failure_snapshot_files':sm['file_count'],'failure_snapshot_bytes':sm['total_bytes'],'required_user_action':'Verify/increase active LM Studio context window for the loaded Qwen model, reload it, then request resume; any prompt truncation/compression requires explicit authorization.'}
(R/'failure_validation.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8');(R/'failure_receipt.json').write_text(json.dumps({'captured_at':sm['captured_at'],'failure_time':status.get('time'),'failure':result['error'],'snapshot_integrity':'PASS','checkpoint_validation':'PASS','upstream_commit':commit,'upstream_tracked_source_unchanged':True,'resume_documents':len(ids),'retry_exhausted_at_tokens':16,'current_stage':'awaiting_user_context_configuration'},indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'result':'PASS','checks':len(checks),'persisted_documents':len(docs),'pending_documents':len(ids),'status_only':sorted(extras),'context_floor':16,'snapshot_files':sm['file_count'],'snapshot_bytes':sm['total_bytes']},indent=2,ensure_ascii=False))
