"""Offline integrity and independent unrestricted-greedy checks."""
import math
import sys
import numpy as np
from common import *
sys.path.insert(0,str(ROOT/'experiments/motivation_audit'))
import run_audit as native


def main():
    im=read(RUN/'input_manifest.json');sm=read(RUN/'selection_manifest.json')
    assert native.fingerprint()==im['original_fingerprint']
    h2_inputs=read(ROOT/'experiments/h2_gold_restore/runs/v1/plan.json')['input_sha256']
    assert all(sha(ROOT/p)==value for p,value in h2_inputs.items())
    assert sha(RUN/'selections.json')==sm['selections_sha256']
    assert sha(BASE/'PROTOCOL.md')==sm['protocol_sha256']
    assert all(sha(BASE/name)==sm['code_sha256'][name] for name in ['common.py','prepare.py','select.py'])
    assert all(sha(ROOT/p)==v for p,v in im['trace_and_vector_sha256'].items())
    assert all(sha(ROOT/p)==v for p,v in im['inference_files'].items())
    shared=read(RUN/'shared.json');sim=np.load(RUN/'similarity.npy');encoder=e.init_tokens()
    ix={c:i for i,c in enumerate(shared['vector_ids'])}
    assert sha(RUN/'shared.json')==im['shared_sha256'] and sha(RUN/'similarity.npy')==im['similarity_sha256']
    assert np.allclose(sim,sim.T) and np.allclose(np.diag(sim),1,atol=1e-5)
    rows=read(RUN/'selections.json');assert len(rows)==len({(r['query_id'],r['regime'],r['method']) for r in rows})==660
    forbidden={'gold_answer','gold_doc_ids','generated_answer','h2_cohort','gold_hits','gold_misses','recall'}
    def no_labels(value):
        if isinstance(value,dict):
            assert not (set(value)&forbidden)
            for v in value.values():no_labels(v)
        elif isinstance(value,list):
            for v in value:no_labels(v)
    greedy_steps=0
    for qid in sorted({r['query_id'] for r in rows},key=int):
        q=read(RUN/'inputs'/f'{qid}.json');no_labels(q)
        assert sum(q['adaptive_quota'].values())==q['original_intermediate_quota']
        for n,count in q['adaptive_quota'].items():assert 1<=count<=len(q['anchors'][n]['counter'])
        pool=[r['chunk_id'] for r in q['global_rank']];scores={r['chunk_id']:r['score'] for r in q['global_rank']}
        rel={c:v/max(scores.values()) for c,v in scores.items()}
        for r in [x for x in rows if x['query_id']==qid]:
            selected=r['selected_chunk_ids'];assert len(set(selected))==len(selected)<=30 and set(selected)<=set(pool)
            context=render(q['prefix'],selected,shared['texts']);assert vh(context)==r['context_sha256']
            payload=e.payload(q['question'],context,shared['model'])
            count=sum(len(encoder.encode(m['content'],disallowed_special=())) for m in payload['messages'])
            assert count==r['prompt_tokens']
            if r['regime']=='token_cap':assert count<=q['original_prompt_tokens']
            if r['method']=='Original':
                saved=e.load_trace(ROOT/f'experiments/motivation_audit/traces/clean/{qid}.json.gz')
                assert selected==saved['selected_chunk_ids'] and context==saved['final_context']
            if r['regime']!='fixed_30' or r['method'] not in ['MMR','Coverage']:continue
            covered=set();chosen=[]
            for step,c in enumerate(selected):
                available=set(pool)-set(chosen)
                def utility(other):
                    if r['method']=='MMR':
                        redundancy=max((float(sim[ix[other],ix[d]]) for d in chosen),default=0)
                        return .5*rel[other]-.5*redundancy
                    new=set(q['coverage_features'].get(other,[]))-covered
                    cost=shared['row_tokens'][other][int(step>=10)]
                    return sum(q['coverage_weights'][n] for n in new)/cost
                assert utility(c)>=max(utility(o) for o in available)-1e-10
                covered.update(q['coverage_features'].get(c,[]));chosen.append(c);greedy_steps+=1
    analysis=read(RUN/'analysis.json');assert analysis['selection_manifest_sha256']==sha(RUN/'selection_manifest.json')
    assert all(x['token_cap_violations']==0 for x in analysis['summaries'] if x['regime']=='token_cap')
    plan=read(RUN/'generation_plan.json');assert len(plan['jobs'])==330
    for j in plan['jobs']:
        assert vh(j['payload'])==j['payload_sha256']
        if j['reusable_response']:
            receipt=j['reusable_response'];assert sha(ROOT/receipt['path'])==receipt['file_sha256']
            assert read(ROOT/receipt['path'])['payload']==j['payload']
    result=dict(status='PASS',queries=66,selection_rows=660,unchanged_original_inputs=True,
        exact_original_trace_matches=132,token_cap_violations=0,independent_fixed30_greedy_steps=greedy_steps,
        inference_inputs_contain_no_evaluation_labels=True,new_generation_requests=0,new_retrieval_requests=0,
        generation_plan_prepared=True,h1_h2_protected_inputs_verified=len(h2_inputs))
    write(RUN/'validation.json',result)
    files=[p for p in BASE.rglob('*') if p.is_file() and 'preflight_packing_margin' not in str(p) and '__pycache__' not in str(p) and p.name!='manifest.json']
    write(RUN/'manifest.json',dict(files={str(p.relative_to(ROOT)):sha(p) for p in files}))
    print(result)

if __name__=='__main__':main()
