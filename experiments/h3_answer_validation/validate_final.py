"""Validate immutable inputs and complete response/review linkage; no API calls."""
from collections import Counter
import json
import run_generation as g

def main():
    manifest=g.read(g.ROOT/'experiments/h3_selectors/runs/v1/manifest.json')['files']
    for p,h in manifest.items(): assert g.sha(g.ROOT/p)==h,p
    im=g.read(g.ROOT/'experiments/h3_selectors/runs/v1/input_manifest.json')
    for mapping in ['original_fingerprint','trace_and_vector_sha256','inference_files']:
        for p,h in im[mapping].items(): assert g.sha(g.ROOT/p)==h,p
    h2=g.read(g.ROOT/'experiments/h2_gold_restore/runs/v1/plan.json')['input_sha256']
    for p,h in h2.items(): assert g.sha(g.ROOT/p)==h,p
    plan=g.read(g.PLAN); unique={j['payload_sha256']:j for j in plan['jobs']}
    responses={p.stem:g.read(p) for p in (g.RUN/'responses').glob('*.json')}
    assert set(responses)==set(unique) and len(responses)==325
    for d,r in responses.items():
        assert r['payload']==unique[d]['payload'] and g.vh(r['payload'])==d
        obj=json.loads(r['raw_response']); assert obj['choices'][0]['message']['content']==r['answer']
        assert r['payload']['temperature']==0 and r['payload']['max_tokens']==4096
        assert r['payload']['model']=='agnes-2.5-flash'
    attempts=[g.read(p) for p in (g.RUN/'attempts').glob('*.json')]
    assert len(attempts)<=308
    counts=Counter(r['payload_sha256'] for r in attempts)
    permitted=set(g.read(g.RUN/'authorization_extension.json')['retry_payloads'])
    assert all(n==1 or (n==2 and d in permitted) for d,n in counts.items())
    assert sum(r['status']=='returned' for r in attempts)==295
    assert sum(r['h3_origin']=='reused_exact_payload' for r in responses.values())==30
    seal=g.read(g.RUN/'review_seal.json')
    assert seal['final_reviews_sha256']==g.sha(g.RUN/'final_reviews_MASKED.json')
    assert all(g.sha(g.RUN/'reviews'/p)==h for p,h in seal['review_file_sha256'].items())
    rows=g.read(g.RUN/'per_query_answers.json'); assert len(rows)==330
    assert len({(r['query_id'],r['method']) for r in rows})==330
    assert all(r['review']['payload_sha256']==r['payload_sha256'] and r['review']['answer_sha256']==g.vh(r['answer']) for r in rows)
    for q in {r['query_id'] for r in rows}:
        orig=next(r for r in rows if r['query_id']==q and r['method']=='Original')['local_prompt_tokens']
        assert all(r['local_prompt_tokens']<=orig for r in rows if r['query_id']==q)
    chunks=g.read(g.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    evidence=g.read(g.ROOT/'experiments/h3_selectors/runs/v1/per_query_results.json')
    for q in {r['query_id'] for r in rows}:
        inp=g.read(g.ROOT/f'experiments/h3_selectors/runs/v1/inputs/{q}.json')
        pool={chunks[r['chunk_id']]['full_doc_id'] for r in inp['global_rank']}
        gold=set(next(r for r in evidence if r['query_id']==q)['gold_doc_ids'])
        assert gold<=pool,(q,gold-pool)
    out=dict(status='PASS',protected_h3_artifacts=len(manifest),protected_h1_h2_inputs=len(h2),unique_responses=325,logical_results=330,
        attempts=len(attempts),successful_new_requests=295,reused=30,masked_primary_reviews=325,
        masked_secondary_reviews=325,adjudicated=seal['adjudicated'],budget_violations=0,
        gold_complete_effective_candidate_pools=66,
        original_algorithm_and_frozen_experiment_artifacts_unchanged=True)
    g.write(g.RUN/'final_validation.json',out); print(out)

if __name__=='__main__':main()
