"""Prepare reviewable payloads; never send requests."""
from collections import Counter
from common import *


def main():
    rows=[r for r in read(RUN/'selections.json') if r['regime']=='token_cap']
    shared=read(RUN/'shared.json')
    old={}
    for p in (ROOT/'experiments/h2_gold_restore/runs/v1/responses').glob('*.json'):
        r=read(p)
        if r.get('status')=='returned':
            assert vh(r['payload'])==r['payload_sha256']
            old[r['payload_sha256']]=dict(path=str(p.relative_to(ROOT)),file_sha256=sha(p))
    jobs=[];unique={}
    for r in rows:
        q=read(RUN/'inputs'/f"{r['query_id']}.json")
        context=render(q['prefix'],r['selected_chunk_ids'],shared['texts'])
        assert vh(context)==r['context_sha256']
        payload=e.payload(q['question'],context,shared['model']);digest=vh(payload)
        reuse=old.get(digest)
        jobs.append(dict(query_id=r['query_id'],method=r['method'],regime=r['regime'],
            payload_sha256=digest,prompt_tokens_o200k=r['prompt_tokens'],
            reusable_response=reuse,payload=payload))
        unique.setdefault(digest,jobs[-1])
    pending=[j for h,j in unique.items() if h not in old]
    plan=dict(status='PREPARED_NOT_DISPATCHED',provider='https://apihub.agnes-ai.com/v1',
        model=shared['model'],logical_comparisons=len(jobs),unique_payloads=len(unique),
        reusable_logical_jobs=sum(j['reusable_response'] is not None for j in jobs),
        required_new_unique_requests=len(pending),new_prompt_tokens_o200k=sum(j['prompt_tokens_o200k'] for j in pending),
        new_completion_tokens_upper_bound=4096*len(pending),monetary_cost=None,
        authorization='No H3 external generation authorization supplied. H2 request consent is exhausted and is not reused for new requests.',
        selection_manifest_sha256=sha(RUN/'selection_manifest.json'),jobs=jobs)
    write(RUN/'generation_plan.json',plan)
    print({k:v for k,v in plan.items() if k!='jobs'})

if __name__=='__main__':main()
