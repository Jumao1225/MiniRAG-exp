import pathlib,shutil,hashlib,json,time,os,psutil,subprocess
P=pathlib.Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261106_context_overflow_16/snapshot'; H=json.loads((P/'healthcheck.json').read_text(encoding='utf-8')); D=shutil.disk_usage(P)
if R.exists() or D.free<5*1024**3 or H.get('status',{}).get('stage')!='failed' or any(v.get('alive') for v in H.get('processes',{}).values()): raise SystemExit('snapshot guard failed')
R.mkdir(parents=True); names=['index','logs','repo','data','resume_data_model_reloaded','README.md','manifest.json','status.json','source_sha256.json','data_sha256.json','resume.json','adapter.py','run.py','launch_task.py','verify_results.py','verification.json']
for n in names:
 s=P/n
 if not s.exists(): continue
 d=R/n
 if s.is_dir(): shutil.copytree(s,d,ignore=shutil.ignore_patterns('.env','credentials','*.key','*.token'))
 else: d.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(s,d)
rows=[]
for f in R.rglob('*'):
 if f.is_file() and f.name not in ('sha256_manifest.json','failure_scene.json'):
  h=hashlib.sha256(f.read_bytes()).hexdigest(); rows.append({'path':f.relative_to(R).as_posix(),'sha256':h,'bytes':f.stat().st_size})
(R/'sha256_manifest.json').write_text(json.dumps(rows,indent=2),encoding='utf-8'); st=json.loads((P/'status.json').read_text(encoding='utf-8')); docs=json.loads((P/'index/kv_store_full_docs.json').read_text(encoding='utf-8')); ds=json.loads((P/'index/kv_store_doc_status.json').read_text(encoding='utf-8'))
scene={'captured_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'stage':st['stage'],'pid':st.get('pid'),'parent_alive':False,'documents':len(docs),'doc_status_records':len(ds),'expected_documents':442,'error':'HTTP400 Context size has been exceeded despite unchanged-message max_tokens retry down to 16','upstream_commit':subprocess.check_output(['git','-C',str(P/'repo'),'rev-parse','HEAD'],text=True).strip(),'source_drift':H['source_drift'],'adapter_drift':H['adapter_drift'],'files':len(rows),'bytes':sum(x['bytes'] for x in rows),'secrets_excluded':['.env','credentials','*.key','*.token']};(R/'failure_scene.json').write_text(json.dumps(scene,indent=2),encoding='utf-8');(R/'snapshot_receipt.json').write_text(json.dumps({'result':'PASS','file_count':len(rows),'manifest':'sha256_manifest.json','total_bytes':scene['bytes']},indent=2),encoding='utf-8');print(json.dumps(scene,indent=2))