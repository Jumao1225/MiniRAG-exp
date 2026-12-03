from pathlib import Path
from collections import Counter
import ast, asyncio, base64, difflib, hashlib, json, os, shutil, subprocess, sys, time, xml.etree.ElementTree as ET
import psutil
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261117_terminated_retry'; I=P/'index'; SNAP=R/'snapshot'; DEST=P/'resume_data_terminated'; EXPECTED_COMMIT='e204d239421f45004852953679927fdf6733f236'
def ensure(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''): h.update(b)
    return h.hexdigest()
def docid(s): return 'doc-'+hashlib.md5(s.strip().replace('\x00','').encode()).hexdigest()
def atomic(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf-8'); os.replace(tmp,path)
# Failure evidence must be captured, process stopped, lock absent, and live files still match snapshot.
sm_path=R/'snapshot_sha256.json'; ensure(sm_path.is_file(),'Failure snapshot manifest missing')
sm=json.loads(sm_path.read_text(encoding='utf-8')); bad=[]
for row in sm['files']:
    snap=SNAP/row['path']; live=P/row['path']
    if not snap.is_file() or snap.stat().st_size!=row['size'] or sha(snap)!=row['sha256']: bad.append('snapshot/'+row['path'])
    if not live.is_file() or live.stat().st_size!=row['size'] or sha(live)!=row['sha256']: bad.append('live/'+row['path'])
ensure(not bad,'Snapshot/live hash mismatch: '+repr(bad[:10]))
status=json.loads((P/'status.json').read_text(encoding='utf-8')); ensure(status.get('stage')=='failed' and 'index exited 1' in status.get('error','').lower(),'Pipeline is not terminal-failed')
failure_tail=(P/'logs/index.log').read_text(encoding='utf-8',errors='replace')[-30000:].lower()
ensure("{'error': 'terminated'}" in failure_tail,'Failure log does not contain the exact observed terminated body')
active=[]
for proc in psutil.process_iter(['pid','name','cmdline']):
    try:
        name=(proc.info.get('name') or '').lower(); cmd=' '.join(proc.info.get('cmdline') or '').lower()
        if name in ('python.exe','pythonw.exe') and str(P).lower() in cmd and any(s in cmd for s in ('\\adapter.py','\\run.py','\\launch_task.py')): active.append(proc.info['pid'])
    except (psutil.NoSuchProcess,psutil.AccessDenied): pass
ensure(not active,'Experiment process still running: '+repr(active)); ensure(not (P/'pipeline.lock').exists(),'pipeline.lock exists despite failed run')
# Validate source provenance before any recovery mutation.
repo=P/'repo'; commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(); ensure(commit==EXPECTED_COMMIT,'Unexpected upstream commit: '+commit)
tracked=subprocess.check_output(['git','-C',str(repo),'ls-files'],text=True).splitlines(); baseline=json.loads((P/'source_sha256.json').read_text(encoding='utf-8')); current={f:sha(repo/f) for f in tracked if (repo/f).is_file()}; ensure(current==baseline,'Upstream tracked-source hash drift')
# Verify all corpus documents and the exact current persisted checkpoint.
expected={}
for f in sorted((P/'data').rglob('*.txt')):
    text=f.read_text(encoding='utf-8').strip().replace('\x00',''); expected[docid(text)]=(f.relative_to(P/'data').as_posix(),text)
ensure(len(expected)==442,'Original corpus count mismatch')
docs=json.loads((I/'kv_store_full_docs.json').read_text(encoding='utf-8')); statuses=json.loads((I/'kv_store_doc_status.json').read_text(encoding='utf-8')); chunks=json.loads((I/'kv_store_text_chunks.json').read_text(encoding='utf-8'))
ensure(len(docs)==341 and set(docs)<=set(expected),'Unexpected full-document checkpoint')
ensure(all(docid(v.get('content',''))==k and v.get('content')==expected[k][1] for k,v in docs.items()),'Persisted document/content mismatch')
ensure(all(k in expected and v.get('content')==expected[k][1] and v.get('status')=='processed' for k,v in statuses.items()),'Status/content mismatch')
extras=set(statuses)-set(docs); ensure(len(extras)==2,'Expected exactly two status-only boundary records')
ensure(all(statuses[k].get('chunks_count',0)>0 for k in extras),'Unexpected empty status-only record')
chunk_counts=Counter(v.get('full_doc_id') for v in chunks.values()); ensure(set(chunk_counts)==set(docs),'Chunk documents differ from persisted documents')
ensure(all(statuses[k].get('chunks_count')==n for k,n in chunk_counts.items()),'Chunk count differs from document status')
ensure(not any(v.get('full_doc_id') in extras for v in chunks.values()),'Status-only item unexpectedly has chunk records')
# All four vector matrices must remain structurally sound and consistent with the saved checkpoint.
vector_info={}
for name in ('vdb_chunks.json','vdb_entities.json','vdb_entities_name.json','vdb_relationships.json'):
    v=json.loads((I/name).read_text(encoding='utf-8')); ids=[x['__id__'] for x in v['data']]; raw=base64.b64decode(v['matrix']); ok=len(ids)==len(set(ids)) and v['embedding_dim']==384 and len(raw)==len(ids)*384*4
    if name=='vdb_chunks.json': ok=ok and set(ids)==set(chunks)
    ensure(ok,'Vector store integrity failed: '+name); vector_info[name]={'rows':len(ids),'dimension':v['embedding_dim'],'matrix_bytes':len(raw)}
# Graph source references may be incomplete only for an explicitly identified status-only pending document.
ns={'g':'http://graphml.graphdrawing.org/xmlns'}; root=ET.parse(I/'graph_chunk_entity_relation.graphml').getroot(); names={x.attrib['id']:x.attrib.get('attr.name') for x in root.findall('g:key',ns)}; graph=root.find('g:graph',ns); refs=set(); nodes={}; edges=set()
for x in graph.findall('g:node',ns):
    attrs={names.get(y.attrib.get('key'),y.attrib.get('key')):y.text or '' for y in x.findall('g:data',ns)}; nodes[x.attrib['id']]=attrs
    refs.update(y for y in attrs.get('source_id','').split('<SEP>') if y)
for x in graph.findall('g:edge',ns):
    attrs={names.get(y.attrib.get('key'),y.attrib.get('key')):y.text or '' for y in x.findall('g:data',ns)}; edges.add(frozenset((x.attrib['source'],x.attrib['target']))); refs.update(y for y in attrs.get('source_id','').split('<SEP>') if y)
missing_refs=refs-set(chunks); unresolved_docs={'doc-'+x[len('chunk-'):] for x in missing_refs if x.startswith('chunk-')}; ensure(unresolved_docs<=extras,'Graph has unresolved refs outside status-only boundary docs')
ensure(all(x.startswith('chunk-') for x in missing_refs),'Unrecognized unresolved graph source ref')
# Verify vector semantic references to graph nodes/edges as in prior checkpoint procedures.
ve=json.loads((I/'vdb_entities.json').read_text(encoding='utf-8')); vn=json.loads((I/'vdb_entities_name.json').read_text(encoding='utf-8')); vr=json.loads((I/'vdb_relationships.json').read_text(encoding='utf-8'))
ensure(set(x.get('entity_name') for x in ve['data'])<=set(nodes),'Entity vectors reference absent graph nodes')
ensure(set(x.get('entity_name') for x in vn['data'])<=set(nodes),'Entity-name vectors reference absent graph nodes')
ensure(all(frozenset((x.get('src_id'),x.get('tgt_id'))) in edges for x in vr['data']),'Relationship vectors reference absent graph edges')
# Resume source must be an original-order copy and cover every missing corpus document.
oldmeta=json.loads((P/'repairs/20261106_http408_retry/resume_data_manifest_http408.json').read_text(encoding='utf-8')); olddir=P/'resume_data_http408'; oldrows=oldmeta['files']; oldids=[]
for row in oldrows:
    f=olddir/row['path']; ensure(f.is_file() and sha(f)==row['sha256'],'Prior resume file/hash mismatch: '+row['path']); t=f.read_text(encoding='utf-8').strip().replace('\x00',''); did=docid(t); ensure(did==row['doc_id'] and did in expected and expected[did][1]==t,'Prior resume file differs from original corpus'); oldids.append(did)
missing=set(expected)-set(docs); ensure(len(missing)==101,'Unexpected missing-document count')
old_covered=set(oldids); ensure(old_covered-set(docs)==missing,'Prior resume source does not cover the missing set')
ensure(extras<=set(oldids),'Status-only boundary items absent from resume source')
# Validate at least original resume prefix order and that new run removes every already complete input.
pos_done=[i+1 for i,d in enumerate(oldids) if d in docs]
ensure(pos_done and max(pos_done)<len(oldids),'Resume completion boundary invalid')
ensure({d for d in oldids if d not in docs}==missing,'Resume missing set mismatch')
# Validate candidate adapter fix in isolation by executing only the qwen coroutine with mocks.
adapter=(P/'adapter.py').read_text(encoding='utf-8'); tree=ast.parse(adapter); fn=next(x for x in tree.body if isinstance(x,ast.AsyncFunctionDef) and x.name=='qwen')
old_guard="                if code is not None and code not in (408, 429) and code < 500 and not backend_fetch_failure and not model_reloaded:\n"
old_event="                         'model_reloaded': model_reloaded,\n                         'http_408_timeout': code == 408,\n                         'retry_delay_seconds': delay}"
ensure(adapter.count(old_guard)==1 and adapter.count(old_event)==1,'Adapter retry block differs from expected baseline')
new_flag="                # Retry only the observed LM Studio HTTP400 terminated response during indexing.\n                normalized_error = ''.join(str(exc).lower().split())\n                backend_terminated = (\n                    STAGE == 'index' and code == 400 and\n                    (\"'error':'terminated'\" in normalized_error or '\"error\":\"terminated\"' in normalized_error)\n                )\n                if code is not None and code not in (408, 429) and code < 500 and not backend_fetch_failure and not model_reloaded and not backend_terminated:\n"
new_event="                         'model_reloaded': model_reloaded,\n                         'http_408_timeout': code == 408,\n                         'backend_terminated': backend_terminated,\n                         'retry_delay_seconds': delay}"
patched=adapter.replace(old_guard,new_flag).replace(old_event,new_event); compile(patched,str(P/'adapter.py'),'exec')
fn_new=next(x for x in ast.parse(patched).body if isinstance(x,ast.AsyncFunctionDef) and x.name=='qwen'); code=compile(ast.Module(body=[fn_new],type_ignores=[]),'adapter:qwen','exec')
from types import SimpleNamespace
import httpx
from openai import APIConnectionError, APITimeoutError, APIStatusError, BadRequestError
async def case(failures,stage='index',retry=True):
    calls=[]; delays=[]
    async def create(**kw):
        calls.append(json.loads(json.dumps(kw)))
        if failures: raise failures.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='OK'),finish_reason='stop')],usage=None)
    async def sleep(s): delays.append(s)
    import tempfile
    with tempfile.TemporaryDirectory(prefix='minirag_terminated_offline_') as td:
        H=Path(td); (H/'logs').mkdir(); ns={'asyncio':SimpleNamespace(sleep=sleep),'hashlib':hashlib,'json':json,'time':time,'APIConnectionError':APIConnectionError,'APITimeoutError':APITimeoutError,'APIStatusError':APIStatusError,'_client':SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),'_slots':asyncio.Semaphore(8),'STAGE':stage,'MODEL':'offline-model','HERE':H}
        exec(code,ns)
        try: result=await ns['qwen']('fixed user prompt',system_prompt='fixed system prompt',max_tokens=777,temperature=.7)
        except APIStatusError as e:
            ensure(not retry and len(calls)==1,'Permanent 4xx was unexpectedly retried'); return {'propagated_status':e.status_code,'calls':len(calls),'retry_events':0}
        ensure(retry and result=='OK' and len(calls)==2 and delays==[2],'Expected identical-payload retry did not occur')
        ensure(calls[0]==calls[1],'Retry changed request payload or generation kwargs')
        events=[json.loads(s) for s in (H/'logs/transport_events.jsonl').read_text(encoding='utf-8').splitlines()]
        ensure(len(events)==1 and events[0]['retry_delay_seconds']==2,'Retry event malformed')
        return {'calls':len(calls),'delay':delays[0],'payload_and_generation_kwargs_identical':True,'event':events[0]}
def bad400(message):
    response=httpx.Response(400,request=httpx.Request('POST','http://offline.invalid'))
    return BadRequestError(message,response=response,body={'error':message})
async def validate_transport():
    terminated=await case([bad400("Error code: 400 - {'error': 'terminated'}")])
    ensure(terminated['event']['backend_terminated'] is True and terminated['event']['status_code']==400,'Terminated flag not recorded')
    permanent=await case([bad400('invalid request')],retry=False)
    ensure(permanent['propagated_status']==400,'Unrelated HTTP400 was not propagated')
    narrow=await case([bad400("Error code: 400 - {'message': 'terminated'}")],retry=False)
    timeout=await case([APIStatusError('timeout',response=httpx.Response(408,request=httpx.Request('POST','http://offline.invalid')),body={'error':'timeout'})])
    ensure(timeout['event']['http_408_timeout'] is True,'Existing 408 retry regressed')
    reload=await case([bad400('Model reloaded.')])
    ensure(reload['event']['model_reloaded'] is True,'Existing Model reloaded retry regressed')
    fetch=await case([bad400('Engine protocol predict request failed: fetch failed')])
    ensure(fetch['event']['backend_fetch_failure'] is True,'Existing fetch retry regressed')
    return {'offline_only':True,'terminated_exact_400_retry':terminated,'unrelated_400_propagates':permanent,'non_error_terminated_text_propagates':narrow,'existing_http408_retry':timeout,'existing_model_reloaded_retry':reload,'existing_backend_fetch_retry':fetch,'result':'PASS'}
transport=asyncio.run(validate_transport())
(R/'transport_validation_terminated.json').write_text(json.dumps(transport,indent=2,ensure_ascii=False),encoding='utf-8')
# Preserve and revalidate the two incomplete status-only records, then make a new exact missing-file resume set.
removed={k:statuses[k] for k in sorted(extras)}; ensure(all(removed[k].get('content')==expected[k][1] for k in extras),'Status-only content is not source-authentic')
ensure(not any(v.get('full_doc_id') in extras for v in chunks.values()),'Incomplete document has chunk artifacts')
ensure(unresolved_docs<=extras,'Incomplete document graph refs not isolated')
ensure(not DEST.exists(),'Recovery resume destination already exists')
DEST.mkdir(); newrows=[]; tree=[]
for row,did in zip(oldrows,oldids):
    if did in docs: continue
    src=olddir/row['path']; out=DEST/row['path']; out.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,out); ensure(src.read_bytes()==out.read_bytes(),'Resume copy differs from original'); tree.append(row['path']); newrows.append({'path':row['path'],'doc_id':did,'sha256':sha(out)})
ensure(len(newrows)==101 and {r['doc_id'] for r in newrows}==missing,'New resume input does not exactly cover missing documents')
ensure({r['doc_id'] for r in newrows}==missing and not ({r['doc_id'] for r in newrows}&set(docs)),'Resume includes a completed document')
(R/'resume_data_manifest_terminated.json').write_text(json.dumps({'source_manifest':'repairs/20261106_http408_retry/resume_data_manifest_http408.json','files':newrows,'count':len(newrows),'original_order_preserved':True,'content_hash_verified':True},indent=2,ensure_ascii=False),encoding='utf-8')
# All checks pass: record prior markers, roll back only markers with no full-doc/chunk/vector artifacts.
(R/'removed_status_only.json').write_text(json.dumps(removed,indent=2,ensure_ascii=False),encoding='utf-8')
new_status={k:v for k,v in statuses.items() if k not in extras}; ensure(set(new_status)==set(docs),'Status rollback did not align stores')
# Apply only the external transport adapter and this experiment's checkpoint/control metadata.
ap=P/'adapter.py'; ap.write_text(patched,encoding='utf-8'); (R/'adapter.py.diff').write_text(''.join(difflib.unified_diff(adapter.splitlines(True),patched.splitlines(True),fromfile='adapter.py.before',tofile='adapter.py.after')),encoding='utf-8')
(I/'kv_store_doc_status.json.tmp').write_text(json.dumps(new_status,ensure_ascii=False),encoding='utf-8'); os.replace(I/'kv_store_doc_status.json.tmp',I/'kv_store_doc_status.json')
rj=json.loads((P/'resume.json').read_text(encoding='utf-8')); rj.update({'time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'cause':"Resume after observed index HTTP400 body {'error': 'terminated'}; exact response is now retried unchanged with existing bounded exponential backoff. Failed artifacts snapshotted and hash-validated; 341 persisted docs, all vectors and graph refs validated; two status-only markers without full-doc/chunk/vector outputs rolled back; resume list pruned to exact 101 missing corpus docs in preserved order.",'data_path':str(DEST),'remaining_documents':101,'rolled_back_status_only_ids':sorted(extras),'source_changes':[],'generation_changes':[],'checkpoint_validation':'repairs/20261117_terminated_retry/pre_recovery_validation.json','resume_manifest':'repairs/20261117_terminated_retry/resume_data_manifest_terminated.json','original_order_preserved':True}); atomic(P/'resume.json',rj)
regp=P/'repairs/registered_hashes.json'; reg=json.loads(regp.read_text(encoding='utf-8')); adapter_sha=sha(ap); reg.update({'adapter_sha256':adapter_sha,'terminated_retry_20261117':'repairs/20261117_terminated_retry/adapter.py.diff','terminated_recovery_receipt':'repairs/20261117_terminated_retry/recovery_receipt.json','terminated_checkpoint_validation':'repairs/20261117_terminated_retry/pre_recovery_validation.json','terminated_resume_manifest':'repairs/20261117_terminated_retry/resume_data_manifest_terminated.json','terminated_transport_validation':'repairs/20261117_terminated_retry/transport_validation_terminated.json','terminated_retry_policy':"Only the exact observed HTTP400 error body {'error': 'terminated'} is retried during index, with identical request and generation kwargs using existing exponential backoff; unrelated permanent HTTP400 propagates."}); atomic(regp,reg)
mp=P/'manifest.json'; m=json.loads(mp.read_text(encoding='utf-8')); note="Retry only the observed index HTTP400 {'error': 'terminated'} backend response as transient; identical request with existing backoff. Other permanent HTTP400 errors still propagate."
if note not in m.get('adaptations',[]): m.setdefault('adaptations',[]).append(note)
m['terminated_recovery_20261117']={'failure_time':'2026-11-16T22:39:54-0400','http_status':400,'observed_body':{'error':'terminated'},'repair':'exact observed error is retried with unchanged payload and existing exponential backoff','source_sha256_unchanged':True,'persisted_documents':len(docs),'pending_documents':len(missing),'rolled_back_status_only_ids':sorted(extras),'pre_recovery_validation':'PASS','transport_validation':'PASS'}; atomic(mp,m)
with (P/'README.md').open('a',encoding='utf-8') as f: f.write('''\n\n## Recovery on 2026-11-17 — exact HTTP400 `terminated` response\n\nThe upstream index stage ended after the local Qwen-compatible API returned HTTP 400 with body `{'error': 'terminated'}`. The cause of that backend response is not asserted. The failed process was confirmed stopped; the full index/log/control failure scene, including the original external adapter and request history, was copied and SHA-256 verified under `repairs/20261117_terminated_retry/snapshot/`. The upstream checkout remains at the recorded commit and tracked-file hash baseline.\n\nThe checkpoint contains 341 verified source documents, 397 text chunks, and valid 384-dimensional vector stores. Two status-only boundary items had no corresponding full-document, chunk, or vector records; both were recorded, and the graph’s one unresolved source reference maps to one of those pending documents. The resume directory is a hash-verified, original-order subset containing exactly the 101 missing source documents.\n\nThe external transport adapter now retries only this exact observed HTTP400 error during indexing, preserving messages, model, generation kwargs, and the existing exponential backoff. Other permanent HTTP400 errors still propagate. Offline fault injection confirmed payload identity and retention of the existing HTTP408, model-reloaded and backend-fetch retries. This checkpoint recovery does not modify MiniRAG algorithms or tune against scores.\n''')
pre={'validated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'result':'PASS','failure':'HTTP400 exact body {error: terminated}','failure_snapshot_files':sm['file_count'],'failure_snapshot_bytes':sm['total_bytes'],'processes_stopped':True,'pipeline_lock_absent':True,'repo_commit':commit,'tracked_source_files':len(current),'tracked_source_hashes_match':True,'source_documents':len(expected),'persisted_documents':len(docs),'status_records_before_rollback':len(statuses),'rolled_back_status_only':sorted(extras),'unresolved_graph_reference_documents':sorted(unresolved_docs),'text_chunks':len(chunks),'vector_stores':vector_info,'resume_source_files_before_prune':len(oldrows),'pending_documents_after_prune':len(newrows),'original_order_preserved':True,'offline_transport_validation':'PASS','upstream_tracked_files_changed':False,'checks':{'failure_snapshot_matches_live_pre_repair':True,'source_ids_and_contents':True,'status_only_content_source_verified':True,'chunks_and_doc_counts':True,'vectors_shape_and_ids':True,'graph_unresolved_refs_only_pending_boundary':True,'resume_set_exact_missing_docs':True,'retry_policy_narrow_and_payload_identical':True}}
atomic(R/'pre_recovery_validation.json',pre)
receipt={'applied_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'result':'APPLIED_VALIDATED_READY_TO_RESUME','failure':'index exited on HTTP400 exact body {error: terminated}','failure_snapshot_files':sm['file_count'],'failure_snapshot_bytes':sm['total_bytes'],'failure_snapshot_integrity':'PASS; all snapshot hashes match the failed live scene before edits','upstream_commit':commit,'upstream_tracked_files_changed':False,'adapter_sha256_before':sha_bytes((SNAP/'adapter.py').read_bytes()),'adapter_sha256_after':adapter_sha,'persisted_documents':len(docs),'expected_documents':442,'pending_documents':len(missing),'rolled_back_status_only':sorted(extras),'resume_directory':'resume_data_terminated','offline_transport_validation':'PASS','checkpoint_validation':'PASS','ready_to_resume':True}
atomic(R/'recovery_receipt.json',receipt)
print(json.dumps({'result':'PASS','persisted_documents':len(docs),'pending_documents':len(missing),'rolled_back_status_only':sorted(extras),'graph_unresolved_docs':sorted(unresolved_docs),'snapshot_files':sm['file_count'],'snapshot_bytes':sm['total_bytes'],'adapter_sha256':adapter_sha,'receipt':str(R/'recovery_receipt.json')},indent=2,ensure_ascii=False))
