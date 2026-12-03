from pathlib import Path
from collections import Counter
import base64,hashlib,json,os,subprocess,time,xml.etree.ElementTree as ET
import psutil,httpx
from dotenv import dotenv_values
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029');R=P/'repairs/20261117_context_reload_resume';I=P/'index';EXPECTED='e204d239421f45004852953679927fdf6733f236'
def ensure(x,m):
 if not x:raise RuntimeError(m)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def did(s):return 'doc-'+hashlib.md5(s.strip().replace('\x00','').encode()).hexdigest()
def atomic(p,x):
 t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8');os.replace(t,p)
# Confirm current model is loaded at the reported maximum before touching checkpoint state.
env=dotenv_values(Path(r'D:\Assey\MiniRAG')/'.env',encoding='utf-8-sig');base=env['QWEN_MODEL_BASE_URL'].rstrip('/');root=base[:-3] if base.endswith('/v1') else base
resp=httpx.get(root+'/api/v0/models/qwen2.5-3b-instruct',headers={'Authorization':'Bearer '+env['QWEN_MODEL_API_KEY']},timeout=10,trust_env=False);ensure(resp.status_code==200,'LM Studio model detail endpoint not ready')
model=resp.json();diag={'checked_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'http_status':resp.status_code,'state':model.get('state'),'model_max_context_length':model.get('max_context_length'),'loaded_context_length':model.get('loaded_context_length'),'quantization':model.get('quantization')}
ensure(diag['state']=='loaded','Qwen model is not loaded');ensure(diag['loaded_context_length'] and diag['loaded_context_length']>=32768,'Active loaded context is below the reported max/context requirement')
# No duplicate task/process; pipeline is still the same failed checkpoint.
status=json.loads((P/'status.json').read_text(encoding='utf-8'));ensure(status.get('stage')=='failed' and status.get('pending_documents')==101,'Unexpected status/checkpoint')
ensure(not (P/'pipeline.lock').exists(),'pipeline.lock exists')
active=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  n=(p.info.get('name') or '').lower();c=' '.join(p.info.get('cmdline') or []).lower()
  if n in ('python.exe','pythonw.exe') and str(P).lower() in c and any(q in c for q in ('\\adapter.py','\\run.py','\\launch_task.py')):active.append(p.info['pid'])
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
ensure(not active,'Experiment already active: '+repr(active))
# Upstream provenance remains pristine.
repo=P/'repo';commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip();ensure(commit==EXPECTED,'Unexpected upstream commit')
tracked=subprocess.check_output(['git','-C',str(repo),'ls-files'],text=True).splitlines();source=json.loads((P/'source_sha256.json').read_text(encoding='utf-8'));ensure({p:sha(repo/p) for p in tracked if (repo/p).is_file()}==source,'Upstream source hashes changed')
expected={}
for f in sorted((P/'data').rglob('*.txt')):
 t=f.read_text(encoding='utf-8').strip().replace('\x00','');expected[did(t)]=(f.relative_to(P/'data').as_posix(),t)
ensure(len(expected)==442,'Expected corpus count mismatch')
docs=json.loads((I/'kv_store_full_docs.json').read_text(encoding='utf-8'));st=json.loads((I/'kv_store_doc_status.json').read_text(encoding='utf-8'));chunks=json.loads((I/'kv_store_text_chunks.json').read_text(encoding='utf-8'))
ensure(len(docs)==341 and all(k in expected and did(v.get('content',''))==k and v.get('content')==expected[k][1] for k,v in docs.items()),'Persisted docs invalid')
ensure(all(k in expected and v.get('content')==expected[k][1] and v.get('status')=='processed' for k,v in st.items()),'Status records invalid')
extras=set(st)-set(docs);ensure(extras=={'doc-264f918839fdbd3a4a41689daca64d49'},'Unexpected status-only record')
ensure(st[next(iter(extras))].get('content')==expected[next(iter(extras))][1],'Status-only record content mismatch')
cc=Counter(v.get('full_doc_id') for v in chunks.values());ensure(set(cc)==set(docs) and all(st[k].get('chunks_count')==n for k,n in cc.items()),'Chunk checkpoint mismatch')
ensure(not any(v.get('full_doc_id') in extras for v in chunks.values()),'Status-only doc has chunk output')
# All MiniLM vector artifacts retain their dimensions and chunk identities.
for n in ('vdb_chunks.json','vdb_entities.json','vdb_entities_name.json','vdb_relationships.json'):
 v=json.loads((I/n).read_text(encoding='utf-8'));ids=[x['__id__'] for x in v['data']];mat=base64.b64decode(v['matrix']);ok=len(ids)==len(set(ids)) and v['embedding_dim']==384 and len(mat)==len(ids)*384*4
 if n=='vdb_chunks.json':ok=ok and set(ids)==set(chunks)
 ensure(ok,'Vector artifact failed: '+n)
# The graph's one unresolved source id is the pending, status-only document.
ns={'g':'http://graphml.graphdrawing.org/xmlns'};groot=ET.parse(I/'graph_chunk_entity_relation.graphml').getroot();names={x.attrib['id']:x.attrib.get('attr.name') for x in groot.findall('g:key',ns)};g=groot.find('g:graph',ns);refs=set()
for e in list(g.findall('g:node',ns))+list(g.findall('g:edge',ns)):
 for x in e.findall('g:data',ns):
  if names.get(x.attrib.get('key'),x.attrib.get('key'))=='source_id':refs.update(y for y in (x.text or '').split('<SEP>') if y)
miss=refs-set(chunks);unresolved={'doc-'+x[len('chunk-'):] for x in miss if x.startswith('chunk-')};ensure(unresolved==extras and all(x.startswith('chunk-') for x in miss),'Graph unresolved references outside pending doc')
# Existing resume set is exact and ordered for all remaining source docs.
rm=json.loads((P/'repairs/20261117_terminated_retry/resume_data_manifest_terminated.json').read_text(encoding='utf-8'));rd=P/'resume_data_terminated';rows=rm['files'];ids=[]
for row in rows:
 f=rd/row['path'];t=f.read_text(encoding='utf-8').strip().replace('\x00','');d=did(t);ids.append(d);ensure(sha(f)==row['sha256'] and d==row['doc_id'] and expected[d][1]==t,'Resume input integrity fail: '+row['path'])
missing=set(expected)-set(docs);ensure(len(rows)==101 and len(missing)==101 and set(ids)==missing and len(set(ids))==101,'Resume coverage mismatch')
# Preserve pending status entry; rollback just its marker so upstream re-enqueues it.
removed={k:st[k] for k in sorted(extras)};atomic(R/'removed_status_only.json',removed);st2={k:v for k,v in st.items() if k not in extras};ensure(set(st2)==set(docs),'Status rollback mismatch')
(I/'kv_store_doc_status.json.tmp').write_text(json.dumps(st2,ensure_ascii=False),encoding='utf-8');os.replace(I/'kv_store_doc_status.json.tmp',I/'kv_store_doc_status.json')
# Record runtime configuration and checkpoint continuity, with no algorithm/prompt changes.
manifest=json.loads((P/'manifest.json').read_text(encoding='utf-8'));manifest['context_reload_resume_20261117']={'resumed_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'node_diagnostic':'repairs/20261117_context_reload_resume/node_context.json','model_state':diag['state'],'loaded_context_length':diag['loaded_context_length'],'model_max_context_length':diag['model_max_context_length'],'persisted_documents':len(docs),'pending_documents':len(missing),'rolled_back_status_only':sorted(extras),'checkpoint_validation':'PASS','upstream_commit':commit,'upstream_tracked_source_unchanged':True,'prompt_or_generation_changes':False}
atomic(P/'manifest.json',manifest);atomic(R/'node_context.json',diag)
with (P/'README.md').open('a',encoding='utf-8') as f:f.write(f"\n\n### Resume after node model load (2026-11-17)\n\nThe read-only LM Studio model detail API reported Qwen loaded with context_length={diag['loaded_context_length']} (model maximum {diag['model_max_context_length']}). Before resume, validation confirmed 341 complete documents, 101 exact pending source files, consistent chunks/384-dimensional vector stores, and the sole status-only record `{'doc-264f918839fdbd3a4a41689daca64d49'}` had no full-document/chunk output; its graph reference maps to that pending source. Only that status marker was rolled back to permit the original insertion path to reprocess the document. Prompt, model sampling, retrieval and upstream source were unchanged.\n")
ready={'stage':'recovery_ready','time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'recovery':'node reports Qwen loaded at max context; checkpoint revalidated','pending_documents':len(missing),'parent_pid':None,'child_pid':None,'context_length':diag['loaded_context_length']};atomic(P/'status.json',ready)
receipt={'prepared_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'result':'VALIDATED_READY_TO_RESUME','failed_stage':'index context overflow at max_tokens 16','model_runtime':diag,'source_commit':commit,'upstream_tracked_files_changed':False,'persisted_documents':len(docs),'pending_documents':len(missing),'status_only_rolled_back':sorted(extras),'chunk_records':len(chunks),'graph_unresolved_refs':sorted(miss),'prompt_or_algorithm_changes':False,'checks':'PASS'};atomic(R/'resume_receipt.json',receipt)
print(json.dumps(receipt,ensure_ascii=False,indent=2))
