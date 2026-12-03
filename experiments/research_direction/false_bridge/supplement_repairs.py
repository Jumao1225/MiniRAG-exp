"""Adaptive stronger-control supplement; reuses frozen BGE scores, zero new model calls."""
import asyncio
import time
from run_validation import RUN, read, write, sha, native_runtime, retrieve, paths, visible_reject, pack_path_order, Graph


def select():
    env,enc=native_runtime()
    for track in ['synthetic','real']:
        corpus=read(RUN/track/'input.json')
        source=read(RUN/track/'selections.json')
        scores=read(RUN/track/'bge_scores.json')['scores']
        records=[]
        for row in source:
            if row['condition']!='Noisy' or row['rate']!=1:continue
            q=next(q for q in corpus['questions'] if q['id']==row['qid'])
            links=corpus['base_links']+row['extra_links']
            start=time.perf_counter()
            # D0: identical key check but only delete from original final context.
            bad={p['facts'][1] for p in row['candidates'] if visible_reject(p['join'],corpus['nodes'])}
            d0=[fid for fid in row['methods']['A_original']['selected'] if fid not in bad]
            # D2: validate all exposed candidate joins, refill from the complete
            # candidate pool, and use the same frozen strong reranker.
            allowed=[p for p in row['candidates'] if not visible_reject(p['join'],corpus['nodes'])]
            ranked=sorted(allowed,key=lambda p:(-scores[q['id']+'::'+p['id']],p['id']))
            graph=Graph(corpus,links,env,row['seed'])
            d2=pack_path_order(ranked,graph,enc)
            # E2 applies the SAME public constraint before graph construction,
            # then exposes and reranks the resulting paths. No Gold is read.
            early=[p for p in links if not visible_reject(p,corpus['nodes'])]
            earlygraph=Graph(corpus,early,env,row['seed'])
            ps=paths(corpus,earlygraph,q)
            ranked_early=sorted(ps,key=lambda p:(-scores[q['id']+'::'+p['id']],p['id']))
            e2=pack_path_order(ranked_early,earlygraph,enc)
            assert d2==e2
            records.append(dict(qid=q['id'],seed=row['seed'],D0_no_refill=d0,
                D2_strong_refill=d2,E2_early_plus_bge=e2,seconds=time.perf_counter()-start))
        write(RUN/track/'supplement_selections.json',records)
        write(RUN/track/'supplement_seal.json',dict(sha256=sha(RUN/track/'supplement_selections.json'),gold_loaded=False,
            adaptive=True,reason='Strengthen late baseline and isolate refill after observing primary results; not an independent preregistered test.',
            extra_model_calls=0))


def evaluate():
    for track in ['synthetic','real']:
        assert sha(RUN/track/'supplement_selections.json')==read(RUN/track/'supplement_seal.json')['sha256']
        gold=read(RUN/'eval_only'/f'{track}_gold.json')
        rows=read(RUN/track/'supplement_selections.json')
        evaluated=read(RUN/track/'evaluated_rows.json')
        summary=[]
        for method in ['D0_no_refill','D2_strong_refill','E2_early_plus_bge']:
            values=[];repairs=breaks=bad=0
            for row in rows:
                g=gold[row['qid']]
                selected=set(row[method])
                complete=int(any(set(p)<=selected for p in g['proofs']))
                original=next(r for r in evaluated if r['condition']=='Noisy' and r['rate']==1 and r['seed']==row['seed'] and r['qid']==row['qid'])
                contamination=int(any(not p['valid_join'] and set(p['facts'])<=selected for p in original['candidates']))
                base=int(any(set(p)<=set(original['methods']['A_original']['selected']) for p in g['proofs']))
                repairs+=int(not base and complete);breaks+=int(base and not complete);bad+=int(not base)
                values.append((complete,contamination))
            summary.append(dict(method=method,n=len(values),complete=sum(x[0] for x in values)/len(values),
                false_context=sum(x[1] for x in values)/len(values),repaired=repairs,
                originally_incomplete=bad,repair_rate=repairs/bad,newly_broken=breaks))
        write(RUN/track/'supplement_metrics.json',summary)
        print(track,summary,flush=True)


if __name__=='__main__':
    import sys
    select() if sys.argv[1]=='select' else evaluate()
