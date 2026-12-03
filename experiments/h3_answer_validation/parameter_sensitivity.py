"""Post-hoc offline parameter diagnosis, not tuned deployment or new QA runs."""
import copy
import importlib.util
import math
import sys
from collections import defaultdict
import numpy as np
import run_generation as g

def main():
    folder=g.ROOT/'experiments/h3_selectors'
    sys.path.insert(0,str(folder))
    from common import native_rank
    spec=importlib.util.spec_from_file_location('frozen_h3_selector',folder/'select.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.ENCODER=module.e.init_tokens()
    run=folder/'runs/v1';shared=g.read(run/'shared.json');sim=np.load(run/'similarity.npy')
    frozen={(r['query_id'],r['method']):r for r in g.read(run/'selections.json') if r['regime']=='token_cap'}
    sys.path.insert(0,str(g.ROOT/'experiments/motivation_audit'));import run_audit as native
    graph=native.gload();env=native.runtime();info={n:set(d.get('source_id','').split('<SEP>')) for n,d in graph.nodes(data=True)}
    config=dict(stage='POST_HOC_DIAGNOSTIC_ONLY',mmr_lambda=[.25,.5,.75,.9,1.],quota_entropy_exponent=[0.,.5,1.],coverage_neighbor_weight=[0.,.1,.5,1.],
        caution='Grid fixed before executing this diagnostic, after H3 offline results were known. No Gold-based parameter is deployed; no new answer requests. Original five-method experiment unchanged.')
    g.write(g.RUN/'parameter_grid.json',config)
    out=[]
    for path in sorted((run/'inputs').glob('*.json'),key=lambda p:int(p.stem)):
        q=g.read(path);qid=q['query_id']
        for lam in config['mmr_lambda']:
            row=module.select_method(q,shared,sim*((1-lam)/lam),'MMR','token_cap')
            if lam==.5:assert row['selected_chunk_ids']==frozen[qid,'MMR']['selected_chunk_ids']
            if lam==1:assert row['selected_chunk_ids']==frozen[qid,'Global']['selected_chunk_ids']
            out.append(dict(query_id=qid,family='MMR',parameter=lam,selected_chunk_ids=row['selected_chunk_ids'],prompt_tokens=row['prompt_tokens']))
        candidate=g.read(g.ROOT/f'experiments/motivation_audit/candidates/{qid}.json')
        for alpha in config['quota_entropy_exponent']:
            anchors=q['anchors'];cap={n:len(r['counter']) for n,r in anchors.items() if r['counter']};quota={n:1 for n in cap};weights={}
            for n in cap:
                vals=np.array([max(0,x['score']) for x in anchors[n]['counter']],dtype=float)
                p=vals/vals.sum() if vals.sum() else np.ones(len(vals))/len(vals)
                h=-sum(float(x)*math.log(float(x)) for x in p if x>0)
                weights[n]=max(0,anchors[n]['score'])*math.exp(alpha*h)
            while sum(quota.values())<q['original_intermediate_quota']:
                best=max((n for n in cap if quota[n]<cap[n]),key=lambda n:weights[n]/(quota[n]+1));quota[best]+=1
            chosen={n:dict(Score=r['score'],Path=[x['chunk_id'] for x in r['counter'][:quota.get(n,0)]]) for n,r in anchors.items()}
            qq=copy.deepcopy(q);qq['adaptive_rank']=native_rank(candidate,chosen,env)
            row=module.select_method(qq,shared,sim,'Adaptive','token_cap')
            if alpha==1:assert row['selected_chunk_ids']==frozen[qid,'Adaptive']['selected_chunk_ids']
            out.append(dict(query_id=qid,family='Adaptive',parameter=alpha,selected_chunk_ids=row['selected_chunk_ids'],prompt_tokens=row['prompt_tokens']))
        for beta in config['coverage_neighbor_weight']:
            nw={n:max(0,r['score']) for n,r in q['anchors'].items()}
            for n,r in q['anchors'].items():
                for neighbor in graph.neighbors(n):nw[neighbor]=max(nw.get(neighbor,0),beta*max(0,r['score'])/math.sqrt(max(1,graph.degree(n))))
            pool={r['chunk_id'] for r in q['global_rank']};features=defaultdict(list);weights={}
            for n in sorted(nw):
                cover=info[n]&pool
                if not cover or nw[n]<=0:continue
                weights[n]=nw[n]*(math.log((len(pool)+1)/(len(cover)+1))+1)
                for c in cover:features[c].append(n)
            qq=copy.deepcopy(q);qq['coverage_features']=dict(features);qq['coverage_weights']=weights
            row=module.select_method(qq,shared,sim,'Coverage','token_cap')
            if beta==.5:assert row['selected_chunk_ids']==frozen[qid,'Coverage']['selected_chunk_ids']
            out.append(dict(query_id=qid,family='Coverage',parameter=beta,selected_chunk_ids=row['selected_chunk_ids'],prompt_tokens=row['prompt_tokens']))
        print('parameter diagnosis selected',qid,flush=True)
    # Freeze every variant before reading evaluation labels; no parameter choice here.
    g.write(g.RUN/'parameter_selections.json',out)
    labels=g.read(g.ROOT/'experiments/motivation_audit/support_mapping.json')
    chunks=g.read(g.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    for r in out:
        gold=set(labels[r['query_id']]['doc_ids']);hit=gold&{chunks[c]['full_doc_id'] for c in r['selected_chunk_ids']}
        r.update(recall=len(hit)/len(gold),complete=hit==gold,hits=len(hit),total=len(gold))
    summaries=[]
    for family in ['MMR','Adaptive','Coverage']:
        for param in sorted({r['parameter'] for r in out if r['family']==family}):
            rr=[r for r in out if r['family']==family and r['parameter']==param]
            summaries.append(dict(family=family,parameter=param,n=len(rr),macro_recall=float(np.mean([r['recall'] for r in rr])),
                micro_recall=sum(r['hits'] for r in rr)/sum(r['total'] for r in rr),complete=sum(r['complete'] for r in rr)))
    g.write(g.RUN/'parameter_sensitivity.json',dict(config=config,summaries=summaries,per_query=out))
    print(summaries)

if __name__=='__main__':main()
