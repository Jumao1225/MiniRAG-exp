"""Independent invariant checks, causal removals, matched EFFECTIVE merge control.

Only this evaluator reads Gold; it does not change any method's predictions.
"""
import asyncio
from collections import defaultdict
import copy
import json
import random
import statistics
from run_validation import RUN, ROOT, BASE, read, write, sha, Graph, UF, paths, retrieve, native_runtime


def bootstrap(values, seed=61018, n=3000):
    rng=random.Random(seed)
    means=sorted(sum(rng.choice(values) for _ in values)/len(values) for _ in range(n))
    return [means[int(.025*n)],means[int(.975*n)]]


def verify(track):
    corpus=read(RUN/track/'input.json')
    seal=read(RUN/track/'selection_seal.json')
    assert sha(RUN/track/'input.json')==seal['input_sha256']
    assert sha(RUN/track/'selections.json')==seal['selections_sha256']
    gold=read(RUN/'eval_only'/f'{track}_gold.json')
    rows=read(RUN/track/'selections.json')
    protocol=read(RUN/'protocol.json')
    env,enc=native_runtime()
    counterfactuals=[]
    factmap={f['id']:f for f in corpus['facts']}
    for q in corpus['questions']:
        all_links=corpus['base_links']+[x['proposed_extra'] for x in corpus['questions']]
        graph=Graph(corpus,all_links,env,17)
        before=paths(corpus,graph,q)
        without=[p for p in all_links if p!=q['proposed_extra']]
        g2=Graph(corpus,without,env,17)
        after=paths(corpus,g2,q)
        new={p['id']:p for p in before if p['id'] not in {p['id'] for p in after}}
        assert len(new)==1
        false=next(iter(new.values()))
        truth=gold[q['id']]
        group=lambda x:truth['identity_group'].get(x,x)
        assert group(false['join'][0])!=group(false['join'][1])
        assert all(any(p['facts']==proof for p in after) for proof in truth['proofs'])
        _,native=asyncio.run(retrieve(corpus,all_links,q,env,17))
        f1,f2=[factmap[x] for x in false['facts']]
        nodepath=[graph.uf.find(x) for x in [f1['s'],f1['o'],f2['o']]]
        assert nodepath in native['native_paths']
        counterfactuals.append(dict(qid=q['id'],removed_merge=q['proposed_extra'],
            false_path=false,source_facts=[f1,f2],identity_groups=[group(x) for x in false['join']],
            native_node_path=nodepath,disappears_when_only_this_merge_removed=True,
            correct_proof_preserved=True,all_other_links_preserved=True))
    replay=[]
    for condition in ['Clean','Noisy','CorrectMerge','NonBridge']:
        for seed in protocol['seeds']:
            row=next(r for r in rows if r['condition']==condition and r['seed']==seed and r['rate']==1 and r['qid']==corpus['questions'][0]['id'])
            links=corpus['base_links']+row['extra_links']
            _,again=asyncio.run(retrieve(corpus,links,corpus['questions'][0],env,seed))
            assert again['selected']==row['native']['selected'] and again['native_paths']==row['native']['native_paths']
            replay.append(dict(condition=condition,seed=seed,exact_match=True))
    for row in rows:
        assert len(enc.encode(row['native']['context'],disallowed_special=()))<=2048
        assert row['methods']['D_validate_refill']['selected']==row['methods']['E_key_fusion']['selected']
    # v2 CorrectMerge re-applies an already true link (idempotent). Supplement it
    # with attributed but isolated duplicate source records: true merge operations
    # now each reduce the cluster count, matching Noisy and NonBridge exactly.
    # No fact rows or model inputs are changed by these supplementary records.
    supplemented=copy.deepcopy(corpus)
    true_pairs=[]
    for q in corpus['questions']:
        original=q['proposed_extra'][0]
        dup='Z:duplicate:'+q['id']
        supplemented['nodes'][dup]=copy.deepcopy(corpus['nodes'][original])
        true_pairs.append([original,dup])
    control=[]
    other_control_replays=0
    for seed in protocol['seeds']:
        order=list(range(24));random.Random(seed).shuffle(order)
        for rate in protocol['rates']:
            chosen=order[:round(rate*24)]
            links=corpus['base_links']+[true_pairs[i] for i in chosen]
            graph=Graph(supplemented,links,env,seed)
            baseline=Graph(supplemented,corpus['base_links'],env,seed)
            effective_reduction=len({baseline.uf.find(x) for x in supplemented['nodes']})-len({graph.uf.find(x) for x in supplemented['nodes']})
            assert effective_reduction==len(chosen)
            complete=[]
            for q in corpus['questions']:
                _,retrieved=asyncio.run(retrieve(supplemented,links,q,env,seed))
                reference=next(r for r in rows if r['condition']=='Clean' and r['rate']==rate and r['seed']==seed and r['qid']==q['id'])
                assert retrieved['selected']==reference['native']['selected']
                complete.append(any(set(p)<=set(retrieved['selected']) for p in gold[q['id']]['proofs']))
            control.append(dict(seed=seed,rate=rate,effective_merges=effective_reduction,
                                n=24,complete=sum(complete),matches_clean_exactly=True))
            # Verify the COMMON added duplicate records also leave Noisy and
            # NonBridge predictions unchanged, rather than assuming neutrality.
            for condition in ['Noisy','NonBridge']:
                extra=[corpus['questions'][i]['proposed_extra' if condition=='Noisy' else 'nonbridge'] for i in chosen]
                changed=Graph(supplemented,corpus['base_links']+extra,env,seed)
                reduction=len({baseline.uf.find(x) for x in supplemented['nodes']})-len({changed.uf.find(x) for x in supplemented['nodes']})
                assert reduction==len(chosen)
                for q in corpus['questions']:
                    _,result=asyncio.run(retrieve(supplemented,corpus['base_links']+extra,q,env,seed))
                    reference=next(r for r in rows if r['condition']==condition and r['rate']==rate and r['seed']==seed and r['qid']==q['id'])
                    assert result['selected']==reference['native']['selected']
                    other_control_replays+=1
    contrasts=[]
    lookup={(r['condition'],r['rate'],r['seed'],r['qid']):r for r in rows}
    def complete(r,m):return int(any(set(p)<=set(r['methods'][m]['selected']) for p in gold[r['qid']]['proofs']))
    for left,right in [('A_original','C_bge_rerank'),('A_original','D_validate_refill'),('D_validate_refill','E_key_fusion')]:
        deltas=[];repaired=0;broken=0;bad=0
        for q in corpus['questions']:
            ds=[]
            for seed in protocol['seeds']:
                r=lookup['Noisy',1,seed,q['id']]
                a,b=complete(r,left),complete(r,right)
                ds.append(b-a)
                repaired+=int(not a and b);broken+=int(a and not b);bad+=int(not a)
            deltas.append(statistics.mean(ds))
        contrasts.append(dict(left=left,right=right,mean_complete_delta=statistics.mean(deltas),
            descriptive_question_cluster_bootstrap_95=bootstrap(deltas),repaired=repaired,
            originally_incomplete=bad,repair_rate=repaired/bad if bad else None,newly_broken=broken))
    write(RUN/track/'causal_counterfactuals.json',counterfactuals)
    write(RUN/track/'effective_correct_merge_control.json',control)
    write(RUN/track/'verification.json',dict(causal_removal_cases=len(counterfactuals),replay=replay,
        same_D_E_selected_contexts=len(rows),contexts_below_cap=True,contrasts=contrasts,
        effective_control_cases=sum(r['n'] for r in control),
        common_duplicate_noise_control_replays=other_control_replays,
        protected_files_unchanged=all(sha(ROOT/p)==h for p,h in protocol['protected_sha256'].items()),
        limits='Effective correct-merge duplicates are isolated attributed records; cluster count is matched, degree/hop placement is not. CI only describes these designed query motifs, not natural KGs.'))
    print(track,json.dumps(contrasts),flush=True)


if __name__=='__main__':
    for track in ['synthetic','real']:verify(track)
