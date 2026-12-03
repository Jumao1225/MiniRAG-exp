import json,hashlib,pathlib,os,shutil,subprocess,sys,time,psutil,difflib
P=pathlib.Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261106_model_reloaded'; STAGE=P/'repairs/pending_judge_row_identity'; REPAIR=R/'apply_recovery.py'; DEST=P/'resume_data_model_reloaded'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def atomic(p,text):
 t=p.with_suffix(p.suffix+'.tmp'); t.write_text(text,encoding='utf-8'); os.replace(t,p)
def ensure(x,msg):
 if not x: raise RuntimeError(msg)
ensure(not (R/'repair_receipt.json').exists(),'Recovery already has a receipt; inspect rather than rerun')
scene=json.loads((R/'failure_scene.json').read_text(encoding='utf-8')); chk=json.loads((R/'pre_recovery_validation.json').read_text(encoding='utf-8')); ensure(chk['result']=='PASS' and not chk['failures'],'Checkpoint validation did not pass')
status=json.loads((P/'status.json').read_text(encoding='utf-8')); ensure(status.get('stage')=='failed','Pipeline is not in failed state')
active=[]
for proc in psutil.process_iter(['pid','cmdline']):
 try:
  c=' '.join(proc.info['cmdline'] or []).lower()
  if (proc.info.get('name') or '').lower() in ('python.exe','pythonw.exe') and str(P).lower() in c and any(x in c for x in ('\\adapter.py','\\run.py','\\launch_task.py')): active.append(proc.info['pid'])
 except (psutil.NoSuchProcess,psutil.AccessDenied): pass
ensure(not active,f'Experiment process still alive: {active}')
lock=P/'pipeline.lock'; ensure(lock.exists() and lock.read_text().strip()=='29332','Unexpected lock state')
try: psutil.Process(29332); raise RuntimeError('Lock PID 29332 is alive')
except psutil.NoSuchProcess: pass
# Validate complete failure snapshot before making changes.
manifest=json.loads((R/'sha256_manifest.json').read_text(encoding='utf-8')); bad=[]
for x in manifest:
 f=R/x['path']
 if not f.is_file() or sha(f)!=x['sha256']: bad.append(x['path'])
ensure(not bad,f'Failure snapshot hash mismatch: {bad[:5]}')
repo=P/'repo'; commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(); ensure(commit=='e204d239421f45004852953679927fdf6733f236','Unexpected upstream commit')
tracked=subprocess.check_output(['git','-C',str(repo),'ls-files'],text=True).splitlines(); base=json.loads((P/'source_sha256.json').read_text(encoding='utf-8')); current={x:sha(repo/x) for x in tracked if (repo/x).is_file()}; ensure(current==base,'Upstream tracked file drift')
ensure(sha(P/'adapter.py')=='f226fa90c722c2b00d9e1082da59c644db2758bb460bf1316c3436d87adea28e','Adapter base hash changed')
ensure(sha(P/'verify_results.py')=='d629cd2ab15c1330497e1beea5c46b5f84a3388a03a64510761e7c671c78e6a2','Verifier base hash changed')
# Prepare an immutable copy of all pre-patch active files.
pre=R/'pre_patch'; pre.mkdir(exist_ok=False)
for n in ('adapter.py','verify_results.py','manifest.json','README.md','resume.json','source_sha256.json','data_sha256.json','status.json','pipeline.lock','repairs/registered_hashes.json','index/kv_store_doc_status.json'):
 src=P/n; out=pre/n; out.parent.mkdir(parents=True,exist_ok=True)
 if src.is_file(): shutil.copy2(src,out)
# Make a clean, source-ordered resume set excluding only fully persisted documents.
ensure(not DEST.exists(),'Resume destination already exists')
docs=json.loads((P/'index/kv_store_full_docs.json').read_text(encoding='utf-8')); source= P/'resume_data_pruned_prefix43'; items=[]
for root,dirs,files in os.walk(source):
 dirs.sort()
 for name in sorted(files):
  if name.endswith('.txt'):
   f=pathlib.Path(root)/name; content=f.read_text(encoding='utf-8').strip().replace('\x00',''); did='doc-'+hashlib.md5(content.encode()).hexdigest()
   if did not in docs: items.append((f.relative_to(source),f,did))
ensure(len(items)==216,'Expected 216 pending source files')
DEST.mkdir()
copy_rows=[]
for rel,src,did in items:
 out=DEST/rel; out.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,out); ensure(src.read_bytes()==out.read_bytes(),f'Copy mismatch {rel}')
 copy_rows.append({'path':rel.as_posix(),'doc_id':did,'sha256':sha(out)})
atomic(R/'resume_data_manifest.json',json.dumps({'files':copy_rows,'count':len(copy_rows),'source_dir':str(source)},indent=2))
# Apply exact staged row-index identity repair to live judge and verifier.
adapter_path=P/'adapter.py'; old=adapter_path.read_text(encoding='utf-8'); newline='\r\n' if '\r\n' in adapter_path.read_bytes().decode('utf-8') else '\n'; a=old.replace('\r\n','\n')
oldkey="        key = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()"
newkey="        key = hashlib.sha256(json.dumps({'row_index': i, 'answer': row}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()"
olditem="            item = {'id': key, 'question':row['Question'], **result, 'judge_model': MODEL}"
newitem="            item = {**result, 'id': key, 'row_index': i, 'question':row['Question'], 'judge_model': MODEL}"
ensure(a.count(oldkey)==1 and a.count(olditem)==1,'Staged judge patch anchors differ')
a=a.replace(oldkey,newkey).replace(olditem,newitem)
fetch="""                backend_fetch_failure = (\n                    code == 400 and\n                    'engine protocol predict request failed: fetch failed' in str(exc).lower()\n                )\n                if code is not None and code != 429 and code < 500 and not backend_fetch_failure:\n"""
fetchnew="""                backend_fetch_failure = (\n                    code == 400 and\n                    'engine protocol predict request failed: fetch failed' in str(exc).lower()\n                )\n                # LM Studio can return this transient HTTP400 while reloading its model.\n                model_reloaded = (\n                    STAGE == 'index' and code == 400 and\n                    'model reloaded' in str(exc).lower()\n                )\n                if code is not None and code != 429 and code < 500 and not backend_fetch_failure and not model_reloaded:\n"""
ensure(a.count(fetch)==1,'Model-reload retry anchor differs')
a=a.replace(fetch,fetchnew)
event="                         'backend_fetch_failure': backend_fetch_failure,\n                         'retry_delay_seconds': delay}"
eventnew="                         'backend_fetch_failure': backend_fetch_failure,\n                         'model_reloaded': model_reloaded,\n                         'retry_delay_seconds': delay}"
ensure(a.count(event)==1,'Transport event anchor differs'); a=a.replace(event,eventnew)
adapter_new=a.replace('\n','\r\n') if newline=='\r\n' else a
adapter_path.write_bytes(adapter_new.encode('utf-8'))
verpath=P/'verify_results.py'; vo=verpath.read_text(encoding='utf-8'); vn="    expected_ids = [hashlib.sha256(json.dumps({'row_index':i,'answer':r},sort_keys=True,ensure_ascii=False).encode()).hexdigest() for i,r in enumerate(answers,1)]\n    require([j.get('row_index') for j in judgments] == list(range(1,638)), 'Judgment row indices differ')"
vo_old="    expected_ids = [hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False).encode()).hexdigest() for r in answers]"
ensure(vo.count(vo_old)==1,'Verifier staged patch anchor differs'); vo=vo.replace(vo_old,vn); verpath.write_text(vo,encoding='utf-8')
# Save diffs and patch provenance.
for name,before,after in [('adapter.py',pre/'adapter.py',adapter_path),('verify_results.py',pre/'verify_results.py',verpath)]:
 diff=''.join(difflib.unified_diff(before.read_text(encoding='utf-8').splitlines(True),after.read_text(encoding='utf-8').splitlines(True),fromfile=name+'.before',tofile=name+'.after'))
 (R/(name+'.diff')).write_text(diff,encoding='utf-8')
# Register modified external files and recovery facts.
regpath=P/'repairs/registered_hashes.json'; reg=json.loads(regpath.read_text(encoding='utf-8')); reg.update({'adapter_sha256':sha(adapter_path),'verifier_sha256':sha(verpath),'repair_receipt_20261106':'repairs/20261106_model_reloaded/repair_receipt.json','checkpoint_validation_20261106':'repairs/20261106_model_reloaded/pre_recovery_validation.json','resume_data_model_reloaded':{'files':216,'manifest':'repairs/20261106_model_reloaded/resume_data_manifest.json'},'adapter_repair_20261106':'repairs/20261106_model_reloaded/adapter.py.diff','verifier_repair_20261106':'repairs/20261106_model_reloaded/verify_results.py.diff','model_reloaded_retry':'Exact observed HTTP400 Model reloaded is retried only during index with unchanged request; see adapter.py diff.'}); atomic(regpath,json.dumps(reg,indent=2))
mp=P/'manifest.json'; m=json.loads(mp.read_text(encoding='utf-8')); m['adaptations'].append('Index-only retry for the observed HTTP400 Model reloaded response; request payload unchanged.'); m['judging']='Qwen self-judge with one-based row-indexed unique identities; same model, not independent judging.'; m['checkpoint_recovery_20261106']={'failed_at':'2026-11-05T22:52:54-0800','verified_documents':226,'remaining_documents':216,'upstream_commit':commit,'upstream_changed':False,'judge_row_identity_repair':'applied and offline validation pending'}; atomic(mp,json.dumps(m,indent=2,ensure_ascii=False))
resume_path=P/'resume.json'; resume=json.loads(resume_path.read_text(encoding='utf-8')); resume.update({'time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'cause':'Resume after observed HTTP400 Model reloaded. Failed checkpoint independently validated; rolled back one premature doc-status record and excluded the 64-document completed resume prefix to avoid duplicate insertion/re-extraction.','data_path':str(DEST),'remaining_documents':216,'processed_resume_prefix_excluded':64,'source_changes':[],'generation_changes':[],'checkpoint_validation':'repairs/20261106_model_reloaded/pre_recovery_validation.json','resume_manifest':'repairs/20261106_model_reloaded/resume_data_manifest.json','original_order_preserved':True}); atomic(resume_path,json.dumps(resume,indent=2,ensure_ascii=False))
# Roll back only the single status entry that lacks its full-doc, chunk, vector and graph records.
sp=P/'index/kv_store_doc_status.json'; sobj=json.loads(sp.read_text(encoding='utf-8')); extra='doc-f47d4d9064343ec0d19c83b327f3a94f'; ensure(set(sobj)-set(docs)=={extra},'Unexpected status-only entries'); removed=sobj.pop(extra); (R/'removed_premature_status.json').write_text(json.dumps({extra:removed},indent=2,ensure_ascii=False),encoding='utf-8'); atomic(sp,json.dumps(sobj,ensure_ascii=False))
# Remove only the stale lock after verifying its pid is dead; preserve its exact contents.
shutil.move(str(lock),str(R/'pipeline.lock.stale'))
receipt={'applied_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'result':'RECOVERY_APPLIED_PENDING_OFFLINE_TESTS_AND_RESTART','failure_snapshot_files':len(manifest),'failure_snapshot_hashes_valid':True,'upstream_commit':commit,'upstream_tracked_unchanged':True,'adapter_base_sha256':'f226fa90c722c2b00d9e1082da59c644db2758bb460bf1316c3436d87adea28e','adapter_sha256_after':sha(adapter_path),'verifier_sha256_before':'d629cd2ab15c1330497e1beea5c46b5f84a3388a03a64510761e7c671c78e6a2','verifier_sha256_after':sha(verpath),'repair_diff_files':['repairs/20261106_model_reloaded/adapter.py.diff','repairs/20261106_model_reloaded/verify_results.py.diff'],'checkpoint_validation':'PASS','rolled_back_status_only_id':extra,'rolled_back_status_sha256_before':hashlib.sha256(json.dumps({extra:removed},ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),'persisted_documents':len(docs),'pending_documents':216,'resume_order_preserved':True,'stale_lock_pid':29332,'stale_lock_pid_alive':False,'old_lock_preserved':'repairs/20261106_model_reloaded/pipeline.lock.stale','judge_row_identity':'one-based row index + full answer row; fresh 637-row judging required','model_reloaded_retry':'exact HTTP400 text match, index only, unchanged request payload'}
atomic(R/'repair_receipt.json',json.dumps(receipt,indent=2,ensure_ascii=False)); print(json.dumps(receipt,indent=2))