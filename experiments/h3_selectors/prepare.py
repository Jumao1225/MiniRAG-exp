"""Replay saved non-Gold inference artifacts; never read support mapping/answers."""
import base64
from collections import defaultdict
import copy
import math
import sys
import numpy as np
from common import *
sys.path.insert(0,str(ROOT/'experiments/h1_evidence_retention'))
import diagnose as h1


def main():
    RUN.mkdir(parents=True,exist_ok=True)
    original=h1.native.fingerprint()
    graph=h1.native.gload();env=h1.native.runtime()
    split=env['split_string_by_multi_markers']
    info={n:(split(d.get('source_id',''),['<SEP>']),split(d.get('description',''),['<SEP>'])) for n,d in graph.nodes(data=True)}
    chunks=read(ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    texts={c:d['content'] for c,d in chunks.items()}
    vector_path=ROOT/'LiHua-World-bge-m3/vdb_chunks.json';vectors=read(vector_path)
    ids=[r['__id__'] for r in vectors['data']]
    assert set(ids)==set(texts) and len(ids)==len(set(ids))
    matrix=np.frombuffer(base64.b64decode(vectors['matrix']),dtype=np.float32).reshape(len(ids),vectors['embedding_dim'])
    matrix=matrix/np.maximum(np.linalg.norm(matrix,axis=1,keepdims=True),1e-12)
    similarity=np.maximum(0,np.clip(matrix@matrix.T,-1,1))
    np.save(RUN/'similarity.npy',similarity)
    encoder=e.init_tokens();token=lambda s:len(encoder.encode(s,disallowed_special=()))
    write(RUN/'shared.json',dict(texts=texts,vector_ids=ids,
        row_tokens={c:[token(e.csv_text([[i,text]])) for i in [0,10]] for c,text in texts.items()},
        model='agnes-2.5-flash'))
    paths=sorted((h1.AUDIT/'traces/clean').glob('*.json.gz'),key=lambda p:int(p.name.split('.')[0]))
    assert len(paths)==66
    tracked={str(vector_path.relative_to(ROOT)):sha(vector_path)}
    for path in paths:
        saved=e.load_trace(path);qid=str(saved['id'])
        cp=h1.AUDIT/'candidates'/f'{qid}.json';candidate=read(cp)
        tracked[str(path.relative_to(ROOT))]=sha(path);tracked[str(cp.relative_to(ROOT))]=sha(cp)
        mapping=h1.inspect_mapping(saved,graph,info,env)
        original_rank=native_rank(candidate,saved['anchor_chunks'],env)
        assert [r['chunk_id'] for r in original_rank[:30]]==saved['selected_chunk_ids']
        expanded=copy.deepcopy(saved['anchor_chunks'])
        for n,r in expanded.items():r['Path']=[v['chunk_id'] for v in mapping['counters'][n]]
        global_rank=native_rank(candidate,expanded,env)
        assert {r['chunk_id'] for r in global_rank}==mapping['effective']
        capacities={n:len(r['Path']) for n,r in expanded.items() if r['Path']}
        quota={n:1 for n in capacities}
        target=sum(min(3,k) for k in capacities.values())
        weights={}
        for n in capacities:
            scores=np.array([max(0,r['score']) for r in mapping['counters'][n]],dtype=float)
            p=scores/scores.sum() if scores.sum() else np.ones(len(scores))/len(scores)
            entropy=-sum(float(x)*math.log(float(x)) for x in p if x>0)
            weights[n]=max(0,expanded[n]['Score'])*math.exp(entropy)
        while sum(quota.values())<target:
            available=[n for n in capacities if quota[n]<capacities[n]]
            best=max(available,key=lambda n:weights[n]/(quota[n]+1))
            quota[best]+=1
        adaptive=copy.deepcopy(expanded)
        for n,r in adaptive.items():r['Path']=r['Path'][:quota.get(n,0)]
        adaptive_rank=native_rank(candidate,adaptive,env)
        # Entity coverage inferred exclusively from the existing query/entity graph.
        node_weights={n:max(0,float(r['Score'])) for n,r in expanded.items()}
        for n in expanded:
            for neighbor in graph.neighbors(n):
                w=.5*max(0,expanded[n]['Score'])/math.sqrt(max(1,graph.degree(n)))
                node_weights[neighbor]=max(node_weights.get(neighbor,0),w)
        pool=set(mapping['effective']);features=defaultdict(list);feature_weights={}
        for n in sorted(node_weights):
            covered=pool&set(info[n][0])
            if not covered:continue
            feature_weights[n]=node_weights[n]*(math.log((len(pool)+1)/(len(covered)+1))+1)
            for c in covered:features[c].append(n)
        prefix=saved['final_context'].split('-----Sources-----')[0]
        assert render(prefix,saved['selected_chunk_ids'],texts)==saved['final_context']
        prompt=e.payload(saved['question'],saved['final_context'],'unused')
        limit=sum(token(m['content']) for m in prompt['messages'])
        empty=e.payload(saved['question'],render(prefix,[],texts),'unused')
        base=sum(token(m['content']) for m in empty['messages'])
        public=dict(query_id=qid,question=saved['question'],entities_from_query=candidate['entities_from_query'],
            prefix=prefix,original_ids=saved['selected_chunk_ids'],original_rank=original_rank,
            global_rank=global_rank,adaptive_rank=adaptive_rank,adaptive_quota=quota,
            quota_weights=weights,original_intermediate_quota=target,
            anchors={n:dict(score=r['Score'],counter=mapping['counters'][n]) for n,r in expanded.items()},
            coverage_features=dict(features),coverage_weights=feature_weights,
            original_prompt_tokens=limit,empty_prompt_tokens=base)
        write(RUN/'inputs'/f'{qid}.json',public)
        print('prepared',qid,'pool',len(pool),'anchors',len(expanded),'targets',len(feature_weights),flush=True)
    assert original==h1.native.fingerprint()
    write(RUN/'input_manifest.json',dict(original_fingerprint=original,trace_and_vector_sha256=tracked,
        inference_files={str(p.relative_to(ROOT)):sha(p) for p in sorted((RUN/'inputs').glob('*.json'))},
        shared_sha256=sha(RUN/'shared.json'),similarity_sha256=sha(RUN/'similarity.npy'),
        preparation='No Gold support mapping, QA labels or generated answers passed to selectors. Existing trace answer field discarded.',
        code_sha256={p.name:sha(p) for p in BASE.glob('*.py')},protocol_sha256=sha(BASE/'PROTOCOL.md')))

if __name__=='__main__':main()
