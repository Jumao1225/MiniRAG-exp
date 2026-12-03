import hashlib, json, os, shutil, subprocess, time
from pathlib import Path
import psutil
P=Path(r'D:\Assey\MiniRAG\experiments\upstream_qwen_20261029'); R=P/'repairs/20261117_terminated_retry'; SNAP=R/'snapshot'
assert json.loads((P/'status.json').read_text(encoding='utf-8'))['stage']=='failed'
active=[]
for p in psutil.process_iter(['pid','name','cmdline']):
    try:
        n=(p.info.get('name') or '').lower(); c=' '.join(p.info.get('cmdline') or []).lower()
        if n in ('python.exe','pythonw.exe') and str(P).lower() in c and any(s in c for s in ('\\adapter.py','\\run.py','\\launch_task.py')): active.append(p.info['pid'])
    except (psutil.NoSuchProcess,psutil.AccessDenied): pass
assert not active, f'Experiment process still active: {active}'
assert not SNAP.exists(), 'Snapshot already exists'
SNAP.mkdir(parents=True)
files=[]
for base in (P/'index', P/'logs'):
    for src in sorted(base.rglob('*')):
        if src.is_file(): files.append(src)
for rel in ('README.md','manifest.json','status.json','adapter.py','run.py','launch_task.py','resume.json','source_sha256.json','data_sha256.json','healthcheck.json','launch_receipt.json','repairs/registered_hashes.json'):
    src=P/rel
    if src.is_file(): files.append(src)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''): h.update(b)
    return h.hexdigest()
rows=[]
for i,src in enumerate(files,1):
    rel=src.relative_to(P); dst=SNAP/rel; dst.parent.mkdir(parents=True,exist_ok=True)
    before=src.stat(); digest=sha(src); shutil.copy2(src,dst)
    assert dst.stat().st_size==before.st_size and sha(dst)==digest, f'snapshot mismatch: {rel}'
    rows.append({'path':rel.as_posix(),'size':before.st_size,'sha256':digest})
    if i%20==0: print(f'snapshotted {i}/{len(files)} files',flush=True)
manifest={'captured_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'files':rows,'file_count':len(rows),'total_bytes':sum(x['size'] for x in rows),'pipeline_lock_present':(P/'pipeline.lock').exists(),'active_pids':active,'failed_status':json.loads((P/'status.json').read_text(encoding='utf-8'))}
(R/'snapshot_sha256.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'snapshot_files':len(rows),'snapshot_bytes':manifest['total_bytes'],'manifest':str(R/'snapshot_sha256.json')},indent=2))
