"""Full-denominator frozen-label + paired source-review delta; no remote judging."""
from __future__ import annotations
from collections import Counter
import csv
from datetime import datetime,timezone
import json
import sys
sys.dont_write_bytecode=True
from local_stage1 import ROOT,BASE,FROZEN,CACHE,read,write,sha,digest,render


def metrics(rows):
    n=len(rows);correct=sum(r['task_verdict']=='correct' for r in rows)
    supported=sum(r['support_verdict']=='fully_supported' for r in rows)
    joint=sum(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported' for r in rows)
    return dict(n=n,correct=correct,ACC=correct/n,fully_supported=supported,
        fully_supported_rate=supported/n,correct_and_fully_supported=joint,
        correct_and_fully_supported_rate=joint/n,error_count=n-correct,error_rate=(n-correct)/n)


def main():
    out=BASE/'answer_verification_v3'
    seal=read(out/'prediction_seal.json');freeze=read(out/'frozen_protocol.json')
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    assert all(sha(ROOT/p)==h for p,h in freeze['code_sha256'].items())
    results=read(out/'verifier_results.json')['rows'];predictions=read(out/'candidate_predictions.json')
    assert len(results)==len(predictions)==637
    paired=read(out/'paired_source_review_61.json');review=read(out/'source_review_28.json')
    changed=[r for r in results if r['changed']]
    assert len(changed)==1 and changed[0]['qid']==paired['qid']
    chunks=read(CACHE/'kv_store_text_chunks.json')
    case=read(out/'source_review_packets'/f"{paired['qid']}.json")
    original_context=read(FROZEN/'contexts'/f"{paired['qid']}.json")['methods']['Hybrid']
    prefix=original_context['context'].split('-----Sources-----')[0]
    assert render(prefix,original_context['selected_chunk_ids'],chunks)==original_context['context']
    for witness in paired['evidence_quotes']:
        source=case['actual_sources'][int(witness['source_id'])]
        assert source['chunk_id']==witness['chunk_id']
        assert witness['quote'] in source['content'] and witness['source_timestamp'] in source['content']
        assert witness['quote'] in case['candidate_answer']
    assert paired['decision']=='accept_source_bounded_candidate'
    # Historical ratings are opened only after rule outputs and paired review
    # were written. They never choose a repair or its replacement text.
    old=read(FROZEN/'evaluation_summary.json')
    base={r['query_id']:dict(qid=r['query_id'],type=r['type'],**r['rating']['rating']) for r in old['rows'] if r['method']=='Hybrid'}
    assert len(base)==637
    assert metrics(list(base.values()))['correct']==567
    audited={q:dict(r) for q,r in base.items()};new={q:dict(r) for q,r in base.items()}
    qid=paired['qid'];old_rating=base[qid]
    audited[qid].update(paired['original']);new[qid].update(paired['candidate'])
    summary=dict(status='COMPLETE_EXPLORATORY_FROZEN_LABEL_PLUS_PAIRED_REVIEW',
        scoring_scope='636 unchanged cases share old same-model automatic ratings; the one changed case is locally re-reviewed in both arms under the same source rubric. Not a new uniform double-review full637 evaluation.',
        source_verified_changed_cases=[qid],old_frozen_baseline=metrics(list(base.values())),
        locally_paired_baseline=metrics(list(audited.values())),postprocessed_exploratory=metrics(list(new.values())),
        old_changed_case_rating=dict(task=old_rating['task_verdict'],support=old_rating['support_verdict']),
        paired_changed_case_ratings=dict(original=paired['original'],candidate=paired['candidate']),
        subgroups={kind:dict(baseline=metrics([r for r in audited.values() if r['type']==kind]),
                            postprocessed=metrics([r for r in new.values() if r['type']==kind])) for kind in ['Multi','Single','Null']},
        verdict_delta=dict(correct=metrics(list(new.values()))['correct']-metrics(list(audited.values()))['correct'],
            fully_supported=metrics(list(new.values()))['fully_supported']-metrics(list(audited.values()))['fully_supported'],
            correct_and_fully_supported=metrics(list(new.values()))['correct_and_fully_supported']-metrics(list(audited.values()))['correct_and_fully_supported']),
        alerts=8,source_confirmed_alerts=review['alert_decisions']['confirmed_issue'],
        false_alarms=review['alert_decisions']['false_alarm'],control_review_counts=review['control_decisions'],
        reviewer='single native Codex AI for changed pair; same-model automatic old labels elsewhere',
        post_hoc_development=True,remote_calls=0,model_forward_passes=0,new_model_generations=0,
        automatically_postprocessed_answers=1,old_answers_unchanged=636,
        quality_limit='Old frozen ratings have source-confirmed weaknesses; absolute full637 values remain provisional. The paired net +1 relies only on the local changed-case review because all other answers are identical.')
    write(out/'exploratory_full637_scores.json',summary)
    write(out/'approved_candidate_predictions.json',predictions)
    with (out/'approved_candidate_predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['qid','type','question','answer','changed','context_sha256','postprocessor'])
        writer.writeheader()
        for row in predictions:
            writer.writerow({k:row[k] for k in writer.fieldnames})
    # No unchanged answer was rewritten, and no old file was altered.
    for row in results:
        original=read(ROOT/row['original_response_path'])['answer']
        assert digest(original)==row['original_answer_sha256']
        assert row['changed'] or row['candidate_answer']==original
    assert all(sha(out/p)==h for p,h in seal['files_sha256'].items())
    inputs=read(out/'inference_inputs_manifest.json')
    assert all(sha(ROOT/p)==h for p,h in inputs['input_sha256'].items())
    completed=dict(status='PASS_FULL637_LOCAL_POSTPROCESSING_AND_PAIRED_REVIEW',queries=637,
        predictions_exported=637,changed_answers=1,unchanged_answers=636,
        changed_qids=[qid],accepted_source_review=True,strict_quote_and_timestamp_checks=True,
        inference_reads_gold_or_old_scores=False,predictions_sealed_before_score_access=True,
        input_files_unchanged=True,unit_tests_passed=8,
        official_new_unified_ACC=None,exploratory_scores_file='exploratory_full637_scores.json',
        remote_calls=0,model_forward_passes=0,new_model_generations=0,
        finished_at=datetime.now(timezone.utc).isoformat())
    write(out/'completion_verification.json',completed)
    print(json.dumps({k:summary[k] for k in ['status','old_frozen_baseline','locally_paired_baseline','postprocessed_exploratory','verdict_delta','control_review_counts']},ensure_ascii=False))


if __name__=='__main__':
    main()
