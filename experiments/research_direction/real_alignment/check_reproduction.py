"""Separate stochastic official rerun from exact sealed-prediction replay."""
import subprocess,platform
from run_experiment import *
from retrieval_validation import values

def parse(folder):
    out={}
    for line in (RUN/folder/'tsv/9_eqv.tsv').read_text().splitlines():
        if line:
            a,b,s=line.split('\t');out[a.replace('dbp:','http://dbpedia.org/')]=(b,float(s))
    return out

def main():
    attrs,rels=load();gold=read(RUN/'eval_only/test_reference.json');truth=read(RUN/'eval_only/query_truth.json')
    queries=read(RUN/'public/queries.json');predictions=[parse(x) for x in ['paris','paris_replay']];runs=[]
    for label,pred in zip(['original','independent_repeat'],predictions):
        ct=Counter()
        for a,b in gold.items():
            if a not in pred:ct['unmatched']+=1;continue
            ct['correct_alignment' if pred[a][0]==b else 'reference_disagreement']+=1
        for q in queries:
            target,score=pred.get(q['left'],(None,0));tr=truth[q['id']]
            if target is None:continue
            ct['matched_queries']+=1;ct['wrong_match_queries']+=target!=tr['reference']
            vv=values(attrs[1],rels[1],target,q['property'])
            if vv:
                answer=vv[0];ct['naive_answer_correct']+=answer==tr['answer']
                ct['correct_context']+=target==tr['reference'] and answer==tr['answer']
                ct['false_context']+=target!=tr['reference'];ct['wrong_answer']+=answer!=tr['answer']
        runs.append(dict(run=label,counts=dict(ct)))
    a,b=predictions
    diff=len({(e,z) for e,(z,s) in a.items()} ^ {(e,z) for e,(z,s) in b.items()})
    files=[RUN/'retrieval/selections.json',RUN/'retrieval/metrics.json',RUN/'native/summary.json']
    before={str(p):sha(p) for p in files};steps=[]
    for script,stage in [('retrieval_validation.py','select'),('retrieval_validation.py','evaluate'),('native_replay.py',None)]:
        cmd=[sys.executable,str(BASE/script)]+([stage] if stage else [])
        tic=time.perf_counter();r=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120)
        steps.append(dict(command=cmd,seconds=time.perf_counter()-tic,exit_code=r.returncode))
        assert r.returncode==0,r.stderr
    unchanged={str(p):sha(p)==before[str(p)] for p in files};assert all(unchanged.values())
    splits={name:read(RUN/'eval_only'/f'{name}_reference.json') for name in ['train','valid','test']}
    split_disjoint=all(not (set(splits[a])&set(splits[b])) for a,b in [('train','valid'),('train','test'),('valid','test')])
    assert split_disjoint
    write(RUN/'reproduction_check.json',dict(official_PARIS_pair_sets_identical=diff==0,symmetric_pair_difference=diff,
        official_max_score_difference=max(abs(a[e][1]-b[e][1]) for e in a.keys()&b.keys() if a[e][0]==b[e][0]),
        official_repeat_metrics=runs,sealed_prediction_retrieval_replay_sha_identical=unchanged,
        split_left_entities_disjoint=True,steps=steps,python=sys.version,platform=platform.platform(),
        note='Official multithreaded run is not bitwise reproducible despite disabled entity shuffle; no deterministic seed guarantee is claimed. Frozen predictions replay exactly.'))
    print(json.dumps(dict(runs=runs,official_pair_symmetric_difference=diff,frozen_replay=unchanged),indent=2))

if __name__=='__main__':main()
