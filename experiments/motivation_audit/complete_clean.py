"""Finish available native clean queries in disjoint local worker processes."""
import json, os, subprocess, sys, time
from pathlib import Path
BASE=Path(__file__).resolve().parent
def main():
    # Parsing is separately authorized and managed; no API import/call here.
    end=time.monotonic()+1800
    while True:
        paths=[p for p in (BASE/'query_parsing_authorized').glob('*.json') if p.stem.isdigit()]
        if len(paths)>=66:break
        if time.monotonic()>end: raise TimeoutError('Query parsing did not finish within 30 minutes')
        time.sleep(10)
    subprocess.run([sys.executable,str(BASE/'run_audit.py'),'candidates','--all-clean'],check=True)
    successful=len(list((BASE/'candidates').glob('*.json')))
    running=[];part_size=(successful+3)//4
    for start in range(0,successful,part_size):
        log=(BASE/f'clean_part_{start}.log').open('w',encoding='utf-8')
        proc=subprocess.Popen([sys.executable,str(BASE/'run_audit.py'),'run','--all-clean','--start-index',str(start),'--limit',str(part_size)],stdout=log,stderr=subprocess.STDOUT)
        running.append((start,proc,log));print('start clean part',start,'PID',proc.pid,flush=True)
    for start,proc,log in running:
        code=proc.wait();log.close();print('end clean part',start,code,flush=True)
        if code:raise RuntimeError(f'clean part {start} failed')
    results=[]
    for start,_,_ in running:results+=json.loads((BASE/f'clean_part_{start}.json').read_text(encoding='utf-8'))
    assert len(results)==successful and len({x['query_id'] for x in results})==successful
    (BASE/'all_clean_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print('CLEAN DONE',successful,flush=True)
if __name__=='__main__':main()
