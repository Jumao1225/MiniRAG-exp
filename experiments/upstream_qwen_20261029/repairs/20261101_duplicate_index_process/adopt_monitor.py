"""Observe the existing orphan; never launch inference or modify loaded code."""
import json,os,time,hashlib
from pathlib import Path
import psutil
P=Path(__file__).resolve().parents[2]
PID=12192
CREATED=1793515815.000119

def status(stage,**details):
    value={'stage':stage,'pid':os.getpid(),'time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'adopted_child_pid':PID,'monitor_only':True,**details}
    tmp=P/'status.adopt.tmp';tmp.write_text(json.dumps(value,indent=2),encoding='utf-8');tmp.replace(P/'status.json')

def main():
    guard=P/'repairs/20261101_duplicate_index_process/adopt_monitor.lock'
    with guard.open('x') as f:f.write(str(os.getpid()))
    try:
        while psutil.pid_exists(PID):
            proc=psutil.Process(PID)
            if abs(proc.create_time()-CREATED)>0.01:raise RuntimeError('PID reused')
            args=proc.cmdline()
            if str(P/'adapter.py').lower() not in [str(Path(a)).lower() for a in args] or 'index' not in args:raise RuntimeError('Child identity mismatch')
            status('index',child_pid=PID,log_bytes=(P/'logs/index.log').stat().st_size)
            time.sleep(10)
        docs=json.loads((P/'index/kv_store_full_docs.json').read_text(encoding='utf-8'))
        expected={'doc-'+hashlib.md5(f.read_text(encoding='utf-8').strip().replace('\x00','').encode()).hexdigest() for f in (P/'data').rglob('*.txt')}
        status('index_complete_pending_recovery' if len(expected)==442 and set(docs)==expected else 'failed',saved_documents=len(docs),error='Adopted child ended; independent checkpoint/source verification and pending judge repair required before continuation',child_exit_code_unknown=True)
    finally:guard.unlink(missing_ok=True)
if __name__=='__main__':main()
