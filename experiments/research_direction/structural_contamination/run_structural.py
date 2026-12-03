"""Offline topology/representation/candidate-loss and equal-budget repair audit.

No new generative calls. Selection never reads eval_only; Gold only in evaluate.
"""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import random
import sys
import time

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[2]
OLD=ROOT/'experiments/research_direction/false_bridge/runs/v2'
RUN=BASE/'runs/v1'
sys.path.insert(0,str(ROOT/'experiments/research_direction/false_bridge'))
from run_validation import read,write,sha,Graph,paths,visible_reject,native_runtime,serialize_fact,pack_path_order


def prepare():
    protected=[ROOT/'minirag/operate.py',ROOT/'minirag/utils.py',ROOT/'minirag/kg/networkx_impl.py',
        ROOT/'LiHua-World-bge-m3/graph_chunk_entity_relation.graphml',
        ROOT/'experiments/research_direction/FALSE_BRIDGE_CAUSAL_VALIDATION.md']
    write(RUN/'protocol.json',dict(date='2026-10-19',seeds=[17,29,43],rates=[0,.25,.5,1],initial_k=[1,2],
        total_unique_candidate_budget=2,context_facts=2,context_token_cap=2048,
        methods=['A_clean','B_naive','C_strong_filter','D_repair_refill','E_early'],
        public_signal='same type/functional-key inconsistency predicate for C/D/E, all proposed pairs visible',
        representation='Frozen all-MiniLM-L6-v2 source-fact embeddings, normalized mean of incident facts per fused node; path mean of node vectors',
        budget='All arms capped at two unique candidate path reads; D charges initial reads plus fresh repaired reads, skips valid seen IDs.',
        ambiguity='A Clean is benchmark/constructed control. Non-Oracle C/D/E do not access identity truth or answers.',
        protected_sha256={str(p.relative_to(ROOT)):sha(p) for p in protected},
        old_sha256={str(p.relative_to(ROOT)):sha(p) for t in ['synthetic','real'] for p in [OLD/t/'input.json',OLD/t/'selections.json',OLD/t/'bge_scores.json']}))
    for track in ['synthetic','real']:
        write(RUN/track/'input.json',read(OLD/track/'input.json'))
        write(RUN/'eval_only'/f'{track}_gold.json',read(OLD/'eval_only'/f'{track}_gold.json'))
    print('Prepared; old source and reports remain read-only.')


def embed():
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import numpy as np
    import torch
    from transformers import AutoTokenizer,AutoModel
    torch.set_num_threads(4)
    modelpath=next((Path.home()/'.cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2/snapshots').iterdir())
    tokenizer=AutoTokenizer.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False)
    model=AutoModel.from_pretrained(str(modelpath),local_files_only=True,trust_remote_code=False).eval()
    for track in ['synthetic','real']:
        corpus=read(RUN/track/'input.json')
        items=[('f:'+f['id'],serialize_fact(f,corpus['nodes'])) for f in corpus['facts']]
        items += [('q:'+q['id'],q['question']) for q in corpus['questions']]
        start=time.perf_counter();vectors=[];lengths=[]
        for offset in range(0,len(items),16):
            text=[x[1] for x in items[offset:offset+16]]
            lengths.extend(len(x) for x in tokenizer(text,padding=False,truncation=False)['input_ids'])
            inputs=tokenizer(text,padding=True,truncation=True,max_length=256,return_tensors='pt')
            with torch.inference_mode():
                hidden=model(**inputs).last_hidden_state
                mask=inputs['attention_mask'].unsqueeze(-1)
                pooled=(hidden*mask).sum(1)/mask.sum(1)
                pooled=torch.nn.functional.normalize(pooled,p=2,dim=1)
            vectors.append(pooled.numpy())
        dest=RUN/track/'source_embeddings.npz'
        np.savez_compressed(dest,values=np.concatenate(vectors))
        write(RUN/track/'embedding_manifest.json',dict(ids=[x[0] for x in items],
            model=str(modelpath),max_length=256,truncated=sum(n>256 for n in lengths),pairs=len(items),
            elapsed_seconds=time.perf_counter()-start,input_sha256=sha(RUN/track/'input.json'),
            vector_sha256=sha(dest),model_files_sha256={x.name:sha(x) for x in modelpath.iterdir() if x.name in ['model.safetensors','pytorch_model.bin','config.json','tokenizer.json']}))
        print(track,'embedded',len(items),'max input',max(lengths),flush=True)


def normalized(v):
    import numpy as np
    return v/max(float(np.linalg.norm(v)),1e-12)


def node_vectors(corpus,graph,embeddings):
    import numpy as np
    incident=defaultdict(list)
    for f in corpus['facts']:
        for n in set([graph.uf.find(f['s']),graph.uf.find(f['o'])]):
            incident[n].append(embeddings['f:'+f['id']])
    dim=len(next(iter(embeddings.values())))
    return {n:normalized(np.mean(incident[n],axis=0)) if incident[n] else np.zeros(dim)
            for n in graph._graph.nodes}


def ordered(corpus,g,q,embeddings,nv):
    import numpy as np
    result=paths(corpus,g,q)
    fm={f['id']:f for f in corpus['facts']}
    for p in result:
        f1=fm[p['facts'][0]]
        nodes=[g.uf.find(x) for x in [f1['s'],f1['o'],p['endpoint']]]
        vector=normalized(np.mean([nv[n] for n in nodes],axis=0))
        p['generation_score']=float(vector@embeddings['q:'+q['id']])
    return sorted(result,key=lambda p:(-p['generation_score'],p['id']))


def select():
    import numpy as np
    env,enc=native_runtime()
    protocol=read(RUN/'protocol.json')
    for track in ['synthetic','real']:
        corpus=read(RUN/track/'input.json')
        em=read(RUN/track/'embedding_manifest.json')
        assert em['input_sha256']==sha(RUN/track/'input.json')
        assert em['vector_sha256']==sha(RUN/track/'source_embeddings.npz')
        values=np.load(RUN/track/'source_embeddings.npz')['values']
        embedding=dict(zip(em['ids'],values))
        bge=read(OLD/track/'bge_scores.json')['scores']
        rows=[]
        for seed in protocol['seeds']:
            order=list(range(24));random.Random(seed).shuffle(order)
            clean=Graph(corpus,corpus['base_links'],env,seed)
            cv=node_vectors(corpus,clean,embedding)
            for rate in protocol['rates']:
                extra=[corpus['questions'][i]['proposed_extra'] for i in order[:round(rate*24)]]
                proposed=corpus['base_links']+extra
                # Same public detector receives all pairs in all C/D/E arms.
                start=time.perf_counter()
                rejected=[p for p in proposed if visible_reject(p,corpus['nodes'])]
                signal_seconds=time.perf_counter()-start
                kept=[p for p in proposed if p not in rejected]
                noisy=Graph(corpus,proposed,env,seed)
                early=Graph(corpus,kept,env,seed)
                nv=node_vectors(corpus,noisy,embedding)
                ev=node_vectors(corpus,early,embedding)
                for q in corpus['questions']:
                    clean_paths=ordered(corpus,clean,q,embedding,cv)
                    raw=ordered(corpus,noisy,q,embedding,nv)
                    # Query-time repair fully recomputes the very same view;
                    # no old embedding is reused after a split.
                    late=Graph(corpus,kept,env,seed)
                    lv=node_vectors(corpus,late,embedding)
                    repaired=ordered(corpus,late,q,embedding,lv)
                    eranked=ordered(corpus,early,q,embedding,ev)
                    assert [(p['id'],p['generation_score']) for p in repaired]==[(p['id'],p['generation_score']) for p in eranked]
                    bridge=q['proposed_extra'][0]
                    before=cv[clean.uf.find(bridge)];after=nv[noisy.uf.find(bridge)]
                    clean_neighbors=set(clean._graph.neighbors(clean.uf.find(bridge)))
                    noisy_neighbors=set(noisy._graph.neighbors(noisy.uf.find(bridge)))
                    # Fixed clean node features on the noisy topology isolate
                    # representation changes from candidate-set expansion.
                    frozen={n:cv[clean.uf.find(n)] for n in noisy._graph.nodes}
                    topology_only=ordered(corpus,noisy,q,embedding,frozen)
                    for k in protocol['initial_k']:
                        budget=protocol['total_unique_candidate_budget']
                        first=raw[:k]
                        valid={p['id']:p for p in repaired}
                        retained=[valid[p['id']] for p in first if p['id'] in valid]
                        fresh=[p for p in repaired if p['id'] not in {x['id'] for x in first}][:budget-len(first)]
                        dpool=retained+fresh
                        methods={
                            'A_clean':(clean_paths[:budget],clean,len(clean_paths[:budget])),
                            'B_naive':(first,noisy,len(first)),
                            'C_strong_filter':(retained,noisy,len(first)),
                            'D_repair_refill':(dpool,late,len(first)+len(fresh)),
                            'E_early':(eranked[:budget],early,len(eranked[:budget]))}
                        record=dict(track=track,seed=seed,rate=rate,initial_k=k,qid=q['id'],extra=extra,
                            signal_pair_checks=len(proposed),signal_seconds=signal_seconds,
                            untruncated_paths=[p['id'] for p in raw],initial_paths=[p['id'] for p in first],
                            clean_path_ids=[p['id'] for p in clean_paths],
                            topology_only_order=[p['id'] for p in topology_only],
                            representation_drift=1-float(before@after),clean_degree=len(clean_neighbors),noisy_degree=len(noisy_neighbors),
                            neighborhood_jaccard=len(clean_neighbors&noisy_neighbors)/max(1,len(clean_neighbors|noisy_neighbors)),methods={})
                        for name,(pool,g,reads) in methods.items():
                            if name in ['A_clean','B_naive']:
                                ranked=pool
                            else:
                                ranked=sorted(pool,key=lambda p:(-bge[q['id']+'::'+p['id']],p['id']))
                            selected=pack_path_order(ranked,g,enc)
                            record['methods'][name]=dict(candidate_path_ids=[p['id'] for p in pool],selected=selected,
                                unique_candidate_reads=reads,source_fact_tokens=len(enc.encode('\n'.join(g.chunks[f]['content'] for f in selected),disallowed_special=())),
                                rematerialized=name in ['D_repair_refill','E_early'])
                            assert reads<=budget and len(selected)<=2
                        # Query-time lazy view repair is an independent timing
                        # control: same source/signal/view before its first read.
                        record['D_lazy_before_first']=dict(candidate_path_ids=[p['id'] for p in repaired[:budget]],
                            selected=pack_path_order(sorted(repaired[:budget],key=lambda p:(-bge[q['id']+'::'+p['id']],p['id'])),late,enc),
                            candidate_reads=len(repaired[:budget]))
                        rows.append(record)
                print(track,seed,rate,flush=True)
        write(RUN/track/'selections.json',rows)
        write(RUN/track/'selection_seal.json',dict(sha256=sha(RUN/track/'selections.json'),input_sha256=sha(RUN/track/'input.json'),
            code_sha256=sha(Path(__file__)),gold_read=False))


def evaluate():
    groups=defaultdict(list)
    for track in ['synthetic','real']:
        assert sha(RUN/track/'selections.json')==read(RUN/track/'selection_seal.json')['sha256']
        gold=read(RUN/'eval_only'/f'{track}_gold.json')
        corpus=read(RUN/track/'input.json')
        rows=read(RUN/track/'selections.json')
        bge=read(OLD/track/'bge_scores.json')['scores']
        facts={f['id']:f for f in corpus['facts']}
        records=[]
        for row in rows:
            truth=gold[row['qid']]
            proof_ids={'|'.join(x) for x in truth['proofs']}
            initial_complete=bool(proof_ids & set(row['initial_paths']))
            full_complete=bool(proof_ids & set(row['untruncated_paths']))
            assert full_complete
            for method,m in row['methods'].items():
                selected=set(m['selected'])
                candidate_complete=int(bool(proof_ids & set(m['candidate_path_ids'])))
                context_complete=int(any(set(p)<=selected for p in truth['proofs']))
                false_selected=int(len(selected)==2 and not context_complete)
                values=dict(candidate_complete=candidate_complete,context_complete=context_complete,
                            false_context=false_selected,initial_candidate_lost=int(not initial_complete),
                            full_proof_preserved=int(full_complete),reads=m['unique_candidate_reads'],
                            drift=row['representation_drift'],degree_change=row['noisy_degree']-row['clean_degree'],
                            top1_changed_by_representation=int(row['untruncated_paths'][0]!=row['topology_only_order'][0]),
                            context_tokens=m['source_fact_tokens'])
                groups[track,row['rate'],row['initial_k'],method].append(values)
            assert row['methods']['E_early']['selected']==row['D_lazy_before_first']['selected']
            records.append(dict(qid=row['qid'],seed=row['seed'],rate=row['rate'],initial_k=row['initial_k'],
                full_proof_preserved=full_complete,initial_proof_preserved=initial_complete,
                late_early_same=row['methods']['D_repair_refill']['selected']==row['methods']['E_early']['selected'],
                lazy_early_same=row['D_lazy_before_first']['selected']==row['methods']['E_early']['selected']))
        write(RUN/track/'evaluation_cases.json',records)
        print(track,'strict D=E',sum(x['late_early_same'] for x in records),'/',len(records),flush=True)
    summary=[]
    for (track,rate,k,method),values in groups.items():
        summary.append(dict(track=track,rate=rate,k=k,method=method,n=len(values),
                            **{key:sum(x[key] for x in values)/len(values) for key in values[0]}))
    write(RUN/'metrics.json',summary)
    print(json.dumps([x for x in summary if x['rate']==1 and x['k']==1],indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['prepare','embed','select','evaluate'])
    args=parser.parse_args();globals()[args.stage]()
