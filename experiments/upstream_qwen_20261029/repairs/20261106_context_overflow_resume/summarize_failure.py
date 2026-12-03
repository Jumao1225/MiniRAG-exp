import json,pathlib,collections,hashlib,sys
p=pathlib.Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); r=p/'repairs/20261106_context_overflow_resume/snapshot'; m=json.loads((r/'sha256_manifest.json').read_text(encoding='utf-8')); bad=[]
for x in m:
 f=r/x['path']
 if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=x['sha256']: bad.append(x['path'])
print('SNAPSHOT',len(m),'bad',len(bad),bad[:3])
for name in ['context_recovery.jsonl','transport_events.jsonl']:
 f=p/'logs'/name; print(name,'exists',f.exists())
 if f.exists():
  rows=[]
  for line in f.read_text(encoding='utf-8').splitlines()[-12:]:
   try: x=json.loads(line)
   except: continue
   rows.append({k:x.get(k) for k in ('time','stage','event','attempt','previous_max_tokens','max_tokens','status_code','model_reloaded','backend_fetch_failure','error_type','retry_delay_seconds') if k in x})
  print(json.dumps(rows,ensure_ascii=False))