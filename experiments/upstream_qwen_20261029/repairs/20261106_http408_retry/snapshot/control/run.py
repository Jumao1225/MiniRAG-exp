"""Sequential runner around pristine upstream entry points."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import atexit

HERE = Path(__file__).resolve().parent
REPO = HERE / 'repo'
LOGS = HERE / 'logs'
LOGS.mkdir(exist_ok=True)

def write_status(stage, **details):
    target = HERE / 'status.json'
    tmp = target.with_suffix('.tmp')
    tmp.write_text(json.dumps({'stage':stage, 'pid':os.getpid(), 'time':time.strftime('%Y-%m-%dT%H:%M:%S%z'), **details}, indent=2), encoding='utf-8')
    tmp.replace(target)

def run(stage, args):
    with (LOGS / f'{stage}.log').open('a', encoding='utf-8') as log:
        executable = str(Path(sys.executable).with_name('python.exe')) if os.name == 'nt' else sys.executable
        child = subprocess.Popen([executable, '-X', 'utf8', '-u', str(HERE/'adapter.py'), stage, *args], cwd=REPO, stdout=log, stderr=subprocess.STDOUT,
                                 creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        write_status(stage, child_pid=child.pid)
        while child.poll() is None:
            time.sleep(10)
            write_status(stage, child_pid=child.pid, log_bytes=(LOGS / f'{stage}.log').stat().st_size)
        if child.returncode: raise RuntimeError(f'{stage} exited {child.returncode}; see logs/{stage}.log')

def verify_source():
    import subprocess
    tracked = subprocess.check_output(['git','ls-files'], cwd=REPO, text=True).splitlines()
    hashes = {p:hashlib.sha256((REPO/p).read_bytes()).hexdigest() for p in tracked if (REPO/p).is_file()}
    baseline = json.loads((HERE/'source_sha256.json').read_text())
    assert hashes == baseline, 'Upstream tracked files have changed'

def main():
    import psutil
    lock = HERE / 'pipeline.lock'
    if lock.exists(): raise RuntimeError('Existing pipeline lock; inspect process before resuming')
    with lock.open('x') as f: f.write(str(os.getpid()))
    atexit.register(lambda: lock.unlink(missing_ok=True))
    verify_source()
    data_path = HERE/'data'
    if (HERE/'resume.json').exists():
        recovery = json.loads((HERE/'resume.json').read_text(encoding='utf-8'))
        data_path = Path(recovery['data_path'])
        if not data_path.is_relative_to(HERE) or not data_path.is_dir():
            raise RuntimeError('Invalid recovery input directory')
    args = ['--model','qwen','--workingdir',str(HERE/'index'),
            '--datapath',str(data_path), '--querypath',str(REPO/'dataset/LiHua-World/qa/query_set.csv'),
            '--outputpath',str(HERE/'answers.csv')]
    run('index', args)
    docs = json.loads((HERE/'index/kv_store_full_docs.json').read_text(encoding='utf-8'))
    expected = {'doc-'+hashlib.md5(p.read_text(encoding='utf-8').strip().replace('\x00','').encode()).hexdigest() for p in (HERE/'data').rglob('*.txt')}
    assert len(expected)==442 and not expected-docs.keys(), 'Incomplete document index'
    verify_source()
    run('qa', args)
    verify_source()
    run('judge', [])
    verify_source()
    write_status('complete', result=str(HERE/'acc.json'), source_drift=False)

if __name__=='__main__':
    try: main()
    except Exception as e:
        write_status('failed', error=str(e))
        raise
