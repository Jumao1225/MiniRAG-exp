import pathlib,shutil,hashlib,json,time,os,psutil,subprocess,sys
P=pathlib.Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261106_context_overflow_resume/snapshot'; H=json.loads((P/'healthcheck.json').read_text(encoding='utf-8')); D=shutil.disk_usage(P)
if R.exists(): raise SystemExit('snapshot destination exists')
if D.free<5*1024**3: raise SystemExit('less than 5 GiB free; preserve focused artifacts only')
if H.get('status',{}).get('stage')!='failed' or any(v.get('alive') for v in H.get('processes',{}).values()): raise SystemExit('pipeline not terminal')
R.mkdir(parents=True); names=['index','logs','repo','data','resume_data_model_reloaded','resume_data_pruned_prefix43','README.md','manifest.json','status.json','source_sha256.json','data_sha256.json','resume.json','adapter.py','run.py','launch_task.py','verify_results.py','verification.json']
for name in names:
 src=P/name
 if not src.exists(): continue
 dst=R/name
 if src.is_dir(): shutil.copytree(src,dst,ignore=shutil.ignore_patterns('.env','credentials','*.key','*.token'))
 else: dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
files=[]
for f in R.rglob('*'):
 if f.is_file() and f.name not in ('sha256_manifest.json','failure_scene.json','snapshot_receipt.json'):
  h=hashlib.sha256()
  with f.open('rb') as q:
   for b in iter(lambda:q.read(1<<20),b''): h.update(b)
  files.append({'path':f.relative_to(R).as_posix(),'sha256':h.hexdigest(),'bytes':f.stat().st_size})
(R/'sha256_manifest.json').write_text(json.dumps(files,indent=2),encoding='utf-8')
status=json.loads((P/'status.json').read_text(encoding='utf-8')); full=json.loads((P/'index/kv_store_full_docs.json').read_text(encoding='utf-8')); ds=json.loads((P/'index/kv_store_doc_status.json').read_text(encoding='utf-8')); commit=subprocess.check_output(['git','-C',str(P/'repo'),'rev-parse','HEAD'],text=True).strip()
scene={'captured_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'stage':status.get('stage'),'parent_pid':status.get('pid'),'parent_alive':False,'child_pid':status.get('child_pid'),'reported_full_documents':len(full),'doc_status_records':len(ds),'expected_documents':442,'observed_terminal_error':'HTTP 400 Engine protocol predict stream returned an error: context size has been exceeded','upstream_commit':commit,'source_drift':H.get('source_drift'),'adapter_drift':H.get('adapter_drift'),'snapshot_excludes':['.env','credentials','*.key','*.token'],'sha256_file_count':len(files),'bytes':sum(x['bytes'] for x in files)}
(R/'failure_scene.json').write_text(json.dumps(scene,indent=2),encoding='utf-8'); (R/'snapshot_receipt.json').write_text(json.dumps({'result':'PASS','file_count':len(files),'sha256_manifest':'sha256_manifest.json','total_bytes':sum(x['bytes'] for x in files),'captured_at':scene['captured_at']},indent=2),encoding='utf-8'); print(json.dumps(scene,indent=2))