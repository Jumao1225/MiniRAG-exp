"""Wait for completed local experiments, then build and verify deliverables."""
import json,subprocess,sys,time
from pathlib import Path
BASE=Path(__file__).resolve().parent
def ready():
    try:
        baseline=json.loads((BASE/'all_clean_results.json').read_text(encoding='utf-8'))
        if len(baseline)!=66:return False
        for i in range(24):
            rows=json.loads((BASE/f'workers/results_{i}.json').read_text(encoding='utf-8'))
            if len(rows)!=9:return False
        return True
    except (FileNotFoundError,json.JSONDecodeError):return False
def main():
    deadline=time.monotonic()+1800
    while not ready():
        if time.monotonic()>deadline:raise TimeoutError('Experiments not complete; no partial report promoted to final')
        time.sleep(5)
    for script in ['mechanism_diagnostics.py','natural_audit.py','summarize.py','write_reports.py','check_outputs.py']:
        print('RUN',script,flush=True)
        subprocess.run([sys.executable,str(BASE/script)],check=True)
    print('FINAL DELIVERABLES VERIFIED',flush=True)
if __name__=='__main__':main()
