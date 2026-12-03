"""Resume sealed E1 with bounded retries for Windows file sharing conflicts."""
import json
import os
from pathlib import Path
import runpy
import sys
import time
from datetime import datetime, timezone

BASE = Path(__file__).resolve().parent
RUN = BASE / 'runs/v1'
original_replace = os.replace

def replace_with_retry(source, destination):
    for attempt in range(10):
        try:
            return original_replace(source, destination)
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.2 * (attempt + 1))

def status(stage, **details):
    path = RUN / 'recovery_status.json'
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(dict(stage=stage, pid=os.getpid(),
        utc=datetime.now(timezone.utc).isoformat(), **details), indent=2), encoding='utf-8')
    replace_with_retry(temp, path)

if __name__ == '__main__':
    os.replace = replace_with_retry
    try:
        status('retrieval', repair='bounded retry on file replacement; sealed retrieval algorithm retained')
        sys.argv = [str(BASE / 'retrieve.py'), 'retrieve']
        runpy.run_path(sys.argv[0], run_name='__main__')
        status('evaluation')
        sys.argv = [str(BASE / 'evaluate.py')]
        runpy.run_path(sys.argv[0], run_name='__main__')
        status('complete', report=str(RUN / 'analysis/REPORT.md'))
    except Exception as exc:
        status('failed', error=repr(exc))
        raise
