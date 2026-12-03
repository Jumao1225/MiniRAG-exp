"""Independent final feasibility/monotonicity/source audit, without model calls."""
from collections import Counter
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_mechanism_validation as m

def main():
    start=time.time();run=m.RUN
    seal=m.read(run/'selection_seal.json')
    assert m.sha(run/'selections.json')==seal['selections_sha256']
    assert m.sha(run/'rankings.json')==seal['rankings_sha256']
    assert m.sha(run/'protocol.json')==seal['protocol_sha256']
    assert all(m.sha(m.ROOT/p)==v for p,v in seal['input_sha256'].items())
    raw=m.read(run/'selections.json');ev=m.read(run/'evaluated.json')
    assert len(raw)==len(ev)==66*57
    for a,b in zip(raw,ev):assert all(b[k]==v for k,v in a.items())
    chunks=m.read(m.ROOT/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    mapping=m.read(m.ROOT/'experiments/motivation_audit/support_mapping.json')
    qs={p.stem:m.read(p) for p in (m.H3/'inputs').glob('*.json')}
    pack=m.Packer(m.read(m.H3/'shared.json')['texts'])
    ix={};seen=set();exact=0
    for r in ev:
        q=qs[r['query_id']];ids=r['selected_chunk_ids'];gold=set(mapping[r['query_id']]['doc_ids'])
        pool={v['chunk_id'] for v in q['global_rank']}
        assert len(ids)==len(set(ids)) and set(ids)<=pool
        assert len(ids)<=r['global_k']
        hits=gold&{chunks[c]['full_doc_id'] for c in ids}
        assert set(r['gold_hits'])==hits and r['recall']==len(hits)/len(gold) and r['complete']==(hits==gold)
        tokenkey=(r['query_id'],tuple(ids))
        if tokenkey not in seen:
            assert pack.count(q,ids)==r['prompt_tokens'];seen.add(tokenkey);exact+=1
        if r['budget']!='uncapped':assert r['prompt_tokens']<=r['cap']*(2 if r['budget']=='double' else 1)
        ix[r['query_id'],r['family'],r.get('method','Native'),r['anchor_k'],r['global_k'],r['budget']]=r
    for qid,q in qs.items():
        a=ix[qid,'native_grid','Native','3',30,'original']['selected_chunk_ids']
        assert a==q['original_ids']
        assert ix[qid,'ranking','OriginalPadded','all_common_pool',30,'original']['selected_chunk_ids']==a
        for ak in ['1','3','5','10','all']:
            for budget in ['original','double','uncapped']:
                rr=[ix[qid,'native_grid','Native',ak,k,budget] for k in [15,30,50]]
                assert rr[1]['selected_chunk_ids'][:len(rr[0]['selected_chunk_ids'])]==rr[0]['selected_chunk_ids']
                assert rr[2]['selected_chunk_ids'][:len(rr[1]['selected_chunk_ids'])]==rr[1]['selected_chunk_ids']
                assert rr[0]['recall']<=rr[1]['recall']<=rr[2]['recall']
    oracle=m.read(run/'oracle_repair.json')
    for r in oracle:
        q=qs[r['query_id']];gold=set(mapping[r['query_id']]['doc_ids'])
        ids=r['repaired_ids'];assert gold<={chunks[c]['full_doc_id'] for c in ids}
        assert pack.count(q,ids)==r['repaired_prompt_tokens']
        changes=sum(a!=b for a,b in zip(q['original_ids'],ids))
        assert changes==len(r['baseline_missing'])==r['lower_bound_replacements']
        if r['feasible_at_lower_bound']:
            assert r['min_replacements']==changes and r['repaired_prompt_tokens']<=r['original_cap']
    old={(r['query_id'],r['method']):r for r in m.read(m.H3/'selections.json') if r['regime']=='token_cap'}
    diffs=[]
    for qid in qs:
        current=ix[qid,'ranking','Global','all_common_pool',30,'original']
        if current['selected_chunk_ids']!=old[qid,'Global']['selected_chunk_ids']:
            diffs.append(dict(query_id=qid,new_prompt=current['prompt_tokens'],old_prompt=old[qid,'Global']['prompt_tokens'],
                new_ids=current['selected_chunk_ids'],old_ids=old[qid,'Global']['selected_chunk_ids']))
    supplement_rows=0
    if (run/'supplement/evaluated.json').exists():
        sr=m.read(run/'supplement/evaluated.json');sraw=m.read(run/'supplement/selections.json');sseal=m.read(run/'supplement/selection_seal.json')
        assert len(sr)==len(sraw)==396
        assert m.sha(run/'supplement/selections.json')==sseal['selections_sha256']
        assert m.sha(run/'rankings.json')==sseal['main_rankings_sha256']
        assert m.sha(run/'supplement/protocol.json')==sseal['protocol_sha256']
        for a,r in zip(sraw,sr):
            assert all(r[k]==v for k,v in a.items())
            q=qs[r['query_id']];ids=r['selected_chunk_ids'];gold=set(mapping[r['query_id']]['doc_ids'])
            assert len(ids)==len(set(ids)) and len(ids)<=r['global_k']
            assert pack.count(q,ids)==r['prompt_tokens']
            assert r['complete']==(gold<={chunks[c]['full_doc_id'] for c in ids})
            if r['budget']=='original':assert r['prompt_tokens']<=q['original_prompt_tokens']
        supplement_rows=len(sr)
    files=list(run.rglob('*.json'))+[m.BASE/'EVIDENCE_LOSS_MECHANISM_VALIDATION.md',m.BASE/'run_mechanism_validation.py',m.BASE/'report_mechanism_validation.py',m.BASE/'supplement_mechanism_validation.py',m.BASE/'audit_residual_evidence.py']
    result=dict(status='PASS_INDEPENDENT_FINAL_AUDIT',selection_rows=len(ev),unique_token_recounts=exact,
        source_hashes_verified=True,original_all66_exact=True,token_caps_verified=True,global_k_monotonicity_verified=True,
        oracle_feasibility_and_lower_bound_verified=True,h3_global_packing_differences=diffs,
        supplemental_rows_checked=supplement_rows,
        evaluation_source_sha256={p:m.sha(m.ROOT/p) for p in ['experiments/motivation_audit/support_mapping.json','experiments/h1_evidence_retention/per_query.json','LiHua-World-bge-m3/kv_store_text_chunks.json']},
        output_sha256={str(p.relative_to(m.ROOT)):m.sha(p) for p in files if p.exists() and p.name!='final_audit.json'},
        semantic_gold_verified=False,remote_calls=0,seconds=time.time()-start)
    m.write(run/'final_audit.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ['output_sha256','evaluation_source_sha256','h3_global_packing_differences']},ensure_ascii=False))
    print('Global packing differences vs saved H3:',len(diffs))

if __name__=='__main__':main()
