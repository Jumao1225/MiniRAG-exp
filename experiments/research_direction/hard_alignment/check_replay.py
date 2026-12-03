"""Exact offline replay of frozen-sample auditing, rules and native probe."""
import subprocess,time,platform
from audit_hard import *

def main():
    targets=['truth_ledger.json','baselines/test_selections.json','baselines/metrics.json','graph_replay/cases.json']
    before={p:sha(RUN/p) for p in targets};steps=[]
    for script,args in [('review_truth.py',[]),('baselines.py',['select']),('baselines.py',['evaluate']),('case_replay.py',[])]:
        cmd=[sys.executable,str(BASE/script),*args];start=time.perf_counter()
        result=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120)
        steps.append(dict(command=cmd,exit_code=result.returncode,seconds=time.perf_counter()-start))
        assert result.returncode==0,result.stderr
    repeated={p:sha(RUN/p)==before[p] for p in targets};assert all(repeated.values())
    protocol=read(RUN/'protocol.json');protected={p:sha(ROOT/p)==h for p,h in protocol['source_hashes'].items()};assert all(protected.values())
    assert sha(OLD/'paris/test_predictions.json')==protocol['old_predictions_sha256']
    write(RUN/'reproduction_check.json',dict(frozen_replay_sha256_equal=repeated,protected=protected,steps=steps,
        python=sys.version,platform=platform.platform(),flora_repeated=False,manual_injections=0,new_llm_calls=0))
    print(json.dumps(repeated,indent=2))

if __name__=='__main__':main()
