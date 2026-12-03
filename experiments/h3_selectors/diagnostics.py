"""Post-hoc objective witnesses, using frozen selections and evaluation cases."""
import numpy as np
from common import *


def main():
    shared=read(RUN/'shared.json');sim=np.load(RUN/'similarity.npy')
    encoder=e.init_tokens()
    ix={c:i for i,c in enumerate(shared['vector_ids'])}
    rows=read(RUN/'selections.json');cases=read(RUN/'cases.json');out=[]
    for method,qid in [('Adaptive','61'),('MMR','13'),('Coverage','10'),('Global','10')]:
        q=read(RUN/'inputs'/f'{qid}.json')
        row=next(r for r in rows if r['query_id']==qid and r['method']==method and r['regime']=='token_cap')
        case=next(c for c in cases if c['query_id']==qid and c['method']==method)
        ranks={r['chunk_id']:i+1 for i,r in enumerate(q['global_rank'])}
        rel={r['chunk_id']:r['score']/q['global_rank'][0]['score'] for r in q['global_rank']}
        first=row['selected_chunk_ids'][0]
        witnesses=[]
        for detail in case['details']:
            if detail['direction']!='newly_lost':continue
            for w in detail['candidate_ranks']:
                c=w['chunk_id'];cost=shared['row_tokens'][c][0]
                appended=e.payload(q['question'],render(q['prefix'],row['selected_chunk_ids']+[c],shared['texts']),shared['model'])
                append_tokens=sum(len(encoder.encode(m['content'],disallowed_special=())) for m in appended['messages'])
                witnesses.append(dict(chunk_id=c,timestamp=detail['timestamps'],
                    global_rank=ranks[c],normalized_relevance=rel[c],row_tokens=cost,
                    cosine_to_first_selected=float(sim[ix[c],ix[first]]),
                    mmr_step2_objective=.5*rel[c]-.5*float(sim[ix[c],ix[first]]),
                    initial_coverage_per_token=sum(q['coverage_weights'][n] for n in q['coverage_features'].get(c,[]))/cost,
                    append_prompt_tokens=append_tokens,append_within_token_budget=append_tokens<=q['original_prompt_tokens'],
                    appended_chunk_count=len(row['selected_chunk_ids'])+1,
                    quota_witnesses=[dict(**a,assigned_quota=q['adaptive_quota'].get(a['anchor'])) for a in detail['anchor_witnesses']]))
        preview=[]
        for c in row['selected_chunk_ids'][:5]:
            cost=shared['row_tokens'][c][0]
            preview.append(dict(chunk_id=c,global_rank=ranks[c],text=shared['texts'][c][:350],row_tokens=cost,
                normalized_relevance=rel[c],
                initial_coverage_per_token=sum(q['coverage_weights'][n] for n in q['coverage_features'].get(c,[]))/cost,
                mmr_step2_objective=.5*rel[c]-.5*float(sim[ix[c],ix[first]])))
        out.append(dict(query_id=qid,method=method,chunk_count=row['chunk_count'],
            prompt_tokens=row['prompt_tokens'],token_limit=row['original_prompt_tokens'],
            high_quotas=sorted(q['adaptive_quota'].items(),key=lambda x:-x[1])[:8],
            lost_gold_objective_witnesses=witnesses,selected_previews=preview,
            interpretation='These are post-hoc calculations, not Gold features used by the selectors. MMR values are at step2; coverage ratios are initial, not final gains.'))
    write(RUN/'diagnostics.json',out)
    print('Saved post-hoc objective witnesses')

if __name__=='__main__':main()
