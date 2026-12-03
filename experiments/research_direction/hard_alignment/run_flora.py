"""Bounded unmodified official FLORA identity-initialized structural baseline.
Not the paper's full PEARL/LaBSE literal-embedding configuration.
"""
import os,subprocess,time
from audit_hard import *

def main():
    src=BASE/'vendor/FLORA/src';out=RUN/'flora_identity';out.mkdir(parents=True,exist_ok=True)
    kg=BASE.parent/'real_alignment/data/paris'
    cmd=[sys.executable,str(src/'main.py'),'--kg1',str(kg/'kb1.nt'),'--kg2',str(kg/'kb2.nt'),
        '--string_identity','--workers','1','--bootstrap_workers','1','--subrelation_workers','1',
        '--max_iterations','10','--alpha','3.0','--epsilon','0.01','--output',str(out/'alignment.ttl')]
    env=dict(os.environ,PYTHONPATH=str(BASE/'.deps'),HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
        OMP_NUM_THREADS='4',MKL_NUM_THREADS='4',OPENBLAS_NUM_THREADS='4')
    start=time.perf_counter()
    with (out/'console.log').open('w',encoding='utf-8') as log:
        try:
            p=subprocess.run(cmd,cwd=src,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300)
            result=dict(exit_code=p.returncode,timed_out=False)
        except subprocess.TimeoutExpired:result=dict(exit_code=None,timed_out=True)
    result.update(command=cmd,seconds=time.perf_counter()-start,timeout_seconds=300,
        paper_reproduction=False,setting='official identity-only initialization, bounded10 iterations; no test/training alignments',
        source_commit=read(BASE/'literature/flora_download.json')['commit'])
    write(out/'runtime.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
