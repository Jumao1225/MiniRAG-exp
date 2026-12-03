"""Inference-only evidence selectors. No Gold, QA labels, H2 cohort or answers."""
import math
import time
import numpy as np
from common import *


def select_method(q,shared,similarity,method,regime):
    started=time.perf_counter()
    ordering=q['global_rank'];pool=[r['chunk_id'] for r in ordering]
    ordinal={c:i for i,c in enumerate(pool)}
    raw={r['chunk_id']:r['score'] for r in ordering}
    scale=max(raw.values(),default=1) or 1
    relevance={c:v/scale for c,v in raw.items()}
    vectors={c:i for i,c in enumerate(shared['vector_ids'])}
    row_cost=lambda c,n:shared['row_tokens'][c][int(n>=10)]
    def prompt_count(ids):
        p=e.payload(q['question'],render(q['prefix'],ids,shared['texts']),shared['model'])
        return sum(len(ENCODER.encode(m['content'],disallowed_special=())) for m in p['messages'])
    weights=q['coverage_weights'];features=q['coverage_features']
    gains={c:sum(weights[n] for n in features.get(c,[])) for c in pool}
    inverse={n:[] for n in weights}
    for c in pool:
        for n in features.get(c,[]):inverse[n].append(c)
    selected=[];trace=[];used_cost=0;covered=set();redundancy={c:0. for c in pool}
    if method in ['Original','Global','Adaptive']:
        ranked=q[{'Original':'original_rank','Global':'global_rank','Adaptive':'adaptive_rank'}[method]]
        available=[r['chunk_id'] for r in ranked]
    else:available=list(pool)
    if method=='Original':available=list(q['original_ids'])
    while available and len(selected)<30:
        feasible=available
        if regime=='token_cap' and method!='Original':
            feasible=[c for c in available if used_cost+row_cost(c,len(selected))+q['empty_prompt_tokens']<=q['original_prompt_tokens']+64]
        if not feasible:break
        if method=='MMR':
            c=max(feasible,key=lambda c:(.5*relevance[c]-.5*redundancy[c],-ordinal[c]))
            objective=.5*relevance[c]-.5*redundancy[c]
        elif method=='Coverage':
            c=max(feasible,key=lambda c:(max(0,gains[c])/row_cost(c,len(selected)),relevance[c],-ordinal[c]))
            objective=max(0,gains[c])/row_cost(c,len(selected))
        else:c=feasible[0];objective=raw[c]
        if regime=='token_cap' and method!='Original':
            estimate=used_cost+row_cost(c,len(selected))+q['empty_prompt_tokens']
            if estimate>q['original_prompt_tokens']-64 and prompt_count(selected+[c])>q['original_prompt_tokens']:
                available.remove(c)
                continue
        novel=set(features.get(c,[]))-covered
        trace.append(dict(step=len(selected)+1,chunk_id=c,objective=float(objective),
            relevance=relevance[c],redundancy=redundancy[c],new_coverage_weight=sum(weights[n] for n in novel),
            estimated_row_tokens=row_cost(c,len(selected))))
        selected.append(c);available.remove(c);used_cost+=row_cost(c,len(selected)-1)
        covered.update(novel)
        for n in novel:
            for other in inverse[n]:gains[other]-=weights[n]
        for other in available:
            redundancy[other]=max(redundancy[other],float(similarity[vectors[c],vectors[other]]))
    actual=prompt_count(selected);removed=[]
    if regime=='token_cap':
        while actual>q['original_prompt_tokens']:
            removed.append(selected.pop());trace.pop();actual=prompt_count(selected)
        assert actual<=q['original_prompt_tokens']
    if method=='Original':assert selected==q['original_ids'] and actual==q['original_prompt_tokens']
    assert len(selected)==len(set(selected)) and set(selected)<=set(pool)
    covered=set(n for c in selected for n in features.get(c,[]))
    pairs=[float(similarity[vectors[c],vectors[d]]) for i,c in enumerate(selected) for d in selected[i+1:]]
    return dict(query_id=q['query_id'],method=method,regime=regime,selected_chunk_ids=selected,
        trace=trace,post_count_removed=removed,chunk_count=len(selected),prompt_tokens=actual,
        original_prompt_tokens=q['original_prompt_tokens'],token_ratio=actual/q['original_prompt_tokens'],
        weighted_entity_coverage=sum(weights[n] for n in covered)/sum(weights.values()) if sum(weights.values()) else 1.,
        pairwise_cosine_mean=float(np.mean(pairs)) if pairs else 0.,
        elapsed_seconds=time.perf_counter()-started,
        context_sha256=vh(render(q['prefix'],selected,shared['texts'])))


def main():
    global ENCODER
    ENCODER=e.init_tokens()
    manifest=read(RUN/'input_manifest.json')
    assert sha(RUN/'shared.json')==manifest['shared_sha256'] and sha(RUN/'similarity.npy')==manifest['similarity_sha256']
    shared=read(RUN/'shared.json');similarity=np.load(RUN/'similarity.npy')
    rows=[]
    for path in sorted((RUN/'inputs').glob('*.json'),key=lambda p:int(p.stem)):
        assert sha(path)==manifest['inference_files'][str(path.relative_to(ROOT))]
        q=read(path)
        for regime in ['fixed_30','token_cap']:
            for method in METHODS:rows.append(select_method(q,shared,similarity,method,regime))
        print('selected',q['query_id'],flush=True)
    assert len(rows)==660
    write(RUN/'selections.json',rows)
    write(RUN/'selection_manifest.json',dict(selections_sha256=sha(RUN/'selections.json'),
        input_manifest_sha256=sha(RUN/'input_manifest.json'),code_sha256={p.name:sha(p) for p in BASE.glob('*.py')},
        protocol_sha256=sha(BASE/'PROTOCOL.md'),status='SELECTED_BEFORE_GOLD_EVALUATION',rows=len(rows),
        parameters=dict(mmr_lambda=.5,neighbor_weight=.5,packing_exact_check_window_tokens=64,max_chunks=30,seed=SEED)))

if __name__=='__main__':main()
