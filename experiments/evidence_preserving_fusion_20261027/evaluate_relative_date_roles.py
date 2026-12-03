"""Evaluate composed local repairs with one common paired-review case set."""
from __future__ import annotations
from datetime import datetime,timezone
import csv
import json
import sys
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,FROZEN,read,write,sha,digest
from evaluate_answer_verifier import metrics


def main():
    out=BASE/'answer_verification_v4_1';v3=BASE/'answer_verification_v3'
    seal=read(out/'prediction_seal.json');freeze=read(out/'frozen_protocol.json')
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    assert all(sha(ROOT/p)==h for p,h in freeze['code_sha256'].items())
    predictions=read(out/'candidate_predictions.json');upstream=read(v3/'candidate_predictions.json')
    by_qid={r['qid']:r for r in predictions};v3_by_qid={r['qid']:r for r in upstream}
    reviews=[read(v3/'paired_source_review_61.json'),read(out/'paired_source_review_475.json')]
    paired={r['qid']:r for r in reviews}
    assert set(paired)=={r['qid'] for r in predictions if r['changed']}
    # Verify both whole-answer source decisions and exact quoted witnesses.
    for qid,review in paired.items():
        source_out=out if qid in read(out/'verification_summary.json')['new_relative_date_changes'] else v3
        packet=read(source_out/'source_review_packets'/f'{qid}.json')
        assert packet['candidate_answer']==by_qid[qid]['answer']
        for w in review['evidence_quotes']:
            assert w['quote'] in packet['actual_sources'][int(w['source_id'])]['content']
    # Old ratings are accessed only now, after the v4.1 prediction seal and the
    # new case's source-only paired review have been persisted.
    old_summary=read(FROZEN/'evaluation_summary.json')
    old={r['query_id']:dict(qid=r['query_id'],type=r['type'],**r['rating']['rating'])
         for r in old_summary['rows'] if r['method']=='Hybrid'}
    baseline={q:dict(r) for q,r in old.items()};after_v3={q:dict(r) for q,r in old.items()};after_v4={q:dict(r) for q,r in old.items()}
    adjustments=[]
    for qid,review in paired.items():
        baseline[qid].update(review['original']);after_v3[qid].update(review['original']);after_v4[qid].update(review['candidate'])
        if v3_by_qid[qid]['changed']:
            after_v3[qid].update(review['candidate'])
        adjustments.append(dict(qid=qid,old_task=old[qid]['task_verdict'],old_support=old[qid]['support_verdict'],
            paired_original_task=review['original']['task_verdict'],paired_original_support=review['original']['support_verdict'],
            paired_new_task=review['candidate']['task_verdict'],paired_new_support=review['candidate']['support_verdict']))
    original_results={r['qid']:r for r in read(v3/'verifier_results.json')['rows']}
    for qid,row in by_qid.items():
        original=read(ROOT/original_results[qid]['original_response_path'])['answer']
        assert row['changed'] or row['answer']==original
    n=637;assert len(predictions)==len(old)==n
    result=dict(status='COMPLETE_EXPLORATORY_TWO_CASE_PAIRED_SOURCE_REVIEW',n=n,
        score_provenance='635 unchanged old same-model automatic ratings; both changed cases re-reviewed in original/new arms by one native Codex AI. Not a new unified blinded full637 score.',
        original_frozen=metrics(list(old.values())),paired_baseline=metrics(list(baseline.values())),
        v3_same_paired_review_scope=metrics(list(after_v3.values())),v4_1=metrics(list(after_v4.values())),
        label_adjustments=adjustments,
        delta_vs_paired_baseline={k:metrics(list(after_v4.values()))[k]-metrics(list(baseline.values()))[k]
            for k in ['correct','fully_supported','correct_and_fully_supported']},
        subgroups={t:dict(baseline=metrics([r for r in baseline.values() if r['type']==t]),
                         composed=metrics([r for r in after_v4.values() if r['type']==t])) for t in ['Multi','Single','Null']},
        changed_qids=sorted(paired,key=int),unchanged=635,post_hoc_development=True,
        remote_calls=0,model_forward_passes=0,new_model_generations=0,
        limitation='The additional rule was developed from a previously observed control miss. Net source-reviewed repairs are supported locally; absolute aggregate scores inherit old label error and are exploratory.')
    write(out/'exploratory_full637_scores.json',result)
    write(out/'approved_candidate_predictions.json',predictions)
    with (out/'approved_candidate_predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['qid','type','question','answer','changed','context_sha256','postprocessor'];w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in predictions:
            w.writerow({k:row[k] for k in fields})
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    inp=read(out/'inference_inputs_manifest.json')
    assert all(sha(ROOT/p)==h for p,h in inp['sha256'].items())
    final=dict(status='PASS_FULL637_SOURCE_REVIEWED_COMPOSED_POSTPROCESSING',queries=n,
        changed_qids=sorted(paired,key=int),unchanged=635,
        source_verified_task_corrections=1,source_verified_support_repairs=2,
        original_inputs_and_sealed_predictions_unchanged=True,
        inference_gold_or_rating_reads=0,source_reviews='single native Codex AI, nonblind development review',
        official_new_unified_ACC=None,remote_calls=0,model_forward_passes=0,new_model_generations=0,
        finished_at=datetime.now(timezone.utc).isoformat())
    write(out/'completion_verification.json',final)
    print(json.dumps({k:v for k,v in result.items() if k not in ('subgroups',)},ensure_ascii=False))


if __name__=='__main__':
    main()
