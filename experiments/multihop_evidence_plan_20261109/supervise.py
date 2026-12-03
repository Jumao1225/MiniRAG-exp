"""Observe the launched embedding process, then complete E1 once; no provider requests."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import psutil

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
RUN=BASE/'runs/v1'

def read(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,data):
    p=Path(path); tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); os.replace(tmp,p)
def status(stage,**extra):
    write(RUN/'pipeline_status.json',dict(stage=stage,pid=os.getpid(),
          utc=datetime.now(timezone.utc).isoformat(),scope='E0/E1 only; no generation; no test retrieval',**extra))

def alive(pid,created):
    try:
        p=psutil.Process(pid)
        return abs(p.create_time()-created)<0.01 and p.is_running() and p.status()!=psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess: return False

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--embedding-pid',type=int,required=True)
    ap.add_argument('--embedding-created',type=float,required=True); args=ap.parse_args()
    lock=RUN/'supervisor.lock'
    with lock.open('x',encoding='utf-8') as f: json.dump(dict(pid=os.getpid(),created=psutil.Process().create_time()),f)
    try:
        protected=[BASE/'retrieve.py',BASE/'evaluate.py',RUN/'data/dev_queries.json',
                   RUN/'data/dev_evaluation.json',RUN/'data/split_manifest.json',RUN/'chunks.json']
        hashes={str(p.relative_to(ROOT)):sha(p) for p in protected}
        write(RUN/'pipeline_launch.json',dict(utc=datetime.now(timezone.utc).isoformat(),
              supervisor_pid=os.getpid(),embedding_pid=args.embedding_pid,hashes=hashes,
              executable=sys.executable,network_requests=False))
        start=time.monotonic()
        while alive(args.embedding_pid,args.embedding_created):
            state=read(RUN/'retrieval_status.json')
            status('embedding',embedding_pid=args.embedding_pid,progress=state,
                   elapsed_seconds=round(time.monotonic()-start),
                   warning='Long running; observed, not terminated' if time.monotonic()-start>8*3600 else None)
            time.sleep(30)
        assert (RUN/'embedding_seal.json').exists(), 'Embedding exited without completion seal; no automatic restart'
        executable=str(Path(sys.executable).with_name('python.exe'))
        for stage,command in [('retrieval',[executable,'-X','utf8','-u',str(BASE/'retrieve.py'),'retrieve']),
                              ('evaluation',[executable,'-X','utf8','-u',str(BASE/'evaluate.py')])]:
            assert all(sha(ROOT/p)==h for p,h in hashes.items()), 'Protected input/code changed'
            with (RUN/f'{stage}.log').open('ab',buffering=0) as log:
                proc=subprocess.Popen(command,cwd=str(ROOT),stdout=log,stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                while proc.poll() is None:
                    status(stage,child_pid=proc.pid,log=str(RUN/f'{stage}.log'),
                           progress=read(RUN/'retrieval_status.json'))
                    time.sleep(15)
                assert proc.returncode==0,f'{stage} failed with exit {proc.returncode}; see log; no retry'
        assert (RUN/'analysis/summary.json').exists()
        status('complete',summary=str(RUN/'analysis/summary.json'),report=str(RUN/'analysis/REPORT.md'))
    except Exception as exc:
        status('failed',error=repr(exc),traceback=traceback.format_exc())
        raise
    finally:
        lock.unlink(missing_ok=True)

if __name__=='__main__': main()
