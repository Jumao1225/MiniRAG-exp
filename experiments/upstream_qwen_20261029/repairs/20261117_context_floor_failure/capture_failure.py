import hashlib,json,shutil,time
from pathlib import Path
import psutil
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029');R=P/'repairs/20261117_context_floor_failure';SNAP=R/'snapshot'
status=json.loads((P/'status.json').read_text(encoding='utf-8')); assert status.get('stage')=='failed'
active=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  n=(p.info.get('name') or '').lower();c=' '.join(p.info.get('cmdline') or []).lower()
  if n in ('python.exe','pythonw.exe') and str(P).lower() in c and any(s in c for s in ('\\adapter.py','\\run.py','\\launch_task.py')):active.append(p.info['pid'])
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
assert not active,active
assert not SNAP.exists()
SNAP.mkdir(parents=True); files=[]
for base in (P/'index',P/'logs'):
 files.extend(x for x in sorted(base.rglob('*')) if x.is_file())
for rel in ('README.md','manifest.json','status.json','adapter.py','run.py','launch_task.py','resume.json','source_sha256.json','data_sha256.json','healthcheck.json','launch_receipt.json','repairs/registered_hashes.json'):
 x=P/rel
 if x.is_file():files.append(x)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
rows=[]
for i,src in enumerate(files,1):
 rel=src.relative_to(P);dest=SNAP/rel;dest.parent.mkdir(parents=True,exist_ok=True);d=sha(src);shutil.copy2(src,dest)
 assert dest.stat().st_size==src.stat().st_size and sha(dest)==d,rel
 rows.append({'path':rel.as_posix(),'size':src.stat().st_size,'sha256':d})
 if i%20==0:print(f'snapshotted {i}/{len(files)}',flush=True)
meta={'captured_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'failure':'index HTTP400 nested Context size has been exceeded after retry ladder reached max_tokens=16','status_at_capture':status,'pipeline_lock_present':(P/'pipeline.lock').exists(),'active_pids':active,'files':rows,'file_count':len(rows),'total_bytes':sum(x['size'] for x in rows)}
(R/'snapshot_sha256.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'snapshot_files':len(rows),'snapshot_bytes':meta['total_bytes'],'status':status},indent=2,ensure_ascii=False))
