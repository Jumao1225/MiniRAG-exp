"""Build source-grounded diagnostic inputs; categories are explicit analyst labels."""
import re
from collections import Counter
import run_generation as g

# These labels describe the question's information requirement, not a proven cause.
STRUCTURES={
    'temporal_comparison_of_dated_events':['3','4','9','12','15','16','18','45','52','53','55','57'],
    'unverified_blog_premise':['7','56'],
    'one_conversation_can_establish_opportunity':['33','35'],
    'independent_multi_item_aggregation':['36','48'],
    'single_event_date_lookup':['73']}

def main():
    root=g.ROOT;run=g.RUN
    rows=[r for r in g.read(root/'experiments/h3_selectors/runs/v1/per_query_results.json') if r['regime']=='token_cap']
    byq={q:[r for r in rows if r['query_id']==q] for q in sorted({r['query_id'] for r in rows},key=int)}
    common=[q for q,rr in byq.items() if all(not r['complete'] for r in rr)]
    assert set(common)=={q for v in STRUCTURES.values() for q in v}
    audits={r['query_id']:r for r in g.read(root/'experiments/h2_gold_restore/runs/v1/source_audit.json')}
    docs=g.read(root/'LiHua-World-bge-m3/kv_store_full_docs.json');chunks=g.read(root/'LiHua-World-bge-m3/kv_store_text_chunks.json')
    timestamp_doc={re.search(r'Time: ([^\n]+)',d['content']).group(1):did for did,d in docs.items() if re.search(r'Time: ([^\n]+)',d['content'])}
    out=[]
    for qid in common:
        q=g.read(root/f'experiments/h3_selectors/runs/v1/inputs/{qid}.json');rr=byq[qid]
        structure=next(k for k,v in STRUCTURES.items() if qid in v)
        witness=audits[qid]['minimal_source_timestamp_sets']
        note=audits[qid]['rationale']
        if qid=='33':
            witness=[['20260319_16:00']]
            note='March19 single group conversation introduces Wolfgang/Yuriko and proposes Sunday jam, sufficient for the opportunity question; March18 invitation is not logically necessary.'
        if qid=='35':
            witness=[['20260425_21:00']]
            note='April25 21:00 alone asks Wolfgang/Yuriko to bring Chae to next-night jam and identifies her. This supports the opportunity, not completed attendance. Extra23:30 group Gold is not required.'
        if qid=='3':
            witness=witness+[['20260204_16:00','20260309_12:00']]
            note+=' Alternative later March9 Thursday switch can establish before with explicit Feb4 16:00 thanks for the new schedule. Feb4 15:00 thanks for understanding and plan negotiation is not an explicit thanks for the already-received new schedule, and is not accepted as a standalone substitute.'
        if qid=='9':
            witness=witness+[['20260318_15:10','20260515_12:00'],['20260319_16:00','20260515_12:00']]
            # Exact May15 timestamp is checked below; resolve if prior hour differs.
            may=[t for t in timestamp_doc if t.startswith('20260515') and 'Wolfgang' in docs[timestamp_doc[t]]['content'] and ('pause' in docs[timestamp_doc[t]]['content'].lower() or 'break' in docs[timestamp_doc[t]]['content'].lower())]
            if len(may)==1:witness=[[(may[0] if t=='20260515_12:00' else t) for t in ss] for ss in witness]
            note+=' May15 pause is a legitimate alternative because question does not require earliest pause.'
        source_refs=[]
        for timestamps in witness:
            for t in timestamps:
                assert t in timestamp_doc,(qid,t)
                did=timestamp_doc[t]
                if any(x['doc_id']==did for x in source_refs):continue
                source_refs.append(dict(timestamp=t,doc_id=did,full_text=docs[did]['content'],
                    candidate_chunks=[dict(chunk_id=r['chunk_id'],global_rank=i+1,score=r['score']) for i,r in enumerate(q['global_rank']) if chunks[r['chunk_id']]['full_doc_id']==did]))
        gold=set(rr[0]['gold_doc_ids']);pooldocs={chunks[r['chunk_id']]['full_doc_id'] for r in q['global_rank']}
        assert gold<=pooldocs
        missed_all=set.intersection(*(set(r['gold_misses']) for r in rr))
        out.append(dict(query_id=qid,question=q['question'],requirement_type=structure,
            all_gold_already_in_effective_candidates=True,reference_minimal_witness_sets=witness,
            sufficiency_status='Unverified premise: no explicit blog in mapped sources' if structure=='unverified_blog_premise' else 'Analyst-specified plausible witness sets; not an automated entailment score',
            source_grounding_note=note,reference_sources=source_refs,
            common_missed_doc_ids=sorted(missed_all),
            methods=[dict(method=r['method'],gold_hits=r['gold_hits'],gold_misses=r['gold_misses'],
                selected_chunk_ids=r['selected_chunk_ids'],recall=r['recall']) for r in rr],
            explicit_causal_dependency_established=False,
            causal_caution='Question asks chronology, lookup, opportunity or list aggregation. Temporal precedence is not itself a causal relation; no causal edge is inferred here.'))
    result=dict(scope='19 questions where every method has incomplete Gold documents, not yet the all-method QA-error set',
        n=len(out),requirement_type_counts=dict(Counter(r['requirement_type'] for r in out)),
        initial_candidate_gold_miss_questions=0,common_missing_gold_references=sum(len(r['common_missed_doc_ids']) for r in out),
        cases=out)
    g.write(run/'mechanism_source_inputs.json',result)
    print({k:v for k,v in result.items() if k!='cases'})

if __name__=='__main__':main()
