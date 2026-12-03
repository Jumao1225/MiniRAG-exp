"""Record source-refutable judge outputs without inventing replacement labels."""
from collections import Counter
import experiment as e

key=e.read(e.RUN/'private_case_key.json');final={r['case_id']:r for r in e.read(e.RUN/'final_reviews.json')}
specs=[
 ('3','Structured',['1','2','4','16'],'The judge substitutes the general Feb4 training-plan request for the concrete Thursday rescheduling event. This target-scope problem needs the stated event interpretation, not simple date subtraction.'),
 ('3','Combined',['1','2','4','16'],'The same general-plan substitution is endorsed as correct and fully supported after combined reasoning/verification.'),
 ('10','Verification',['0','2','10'],'The judge endorses no prior Sunday-song discussion, ignoring actual earlier discussions including June24 before June25. Under the uniform before/after rubric, a common-thread/causal requirement is not justified.'),
 ('49','Combined',['0','4','5','7','25'],'Source4 is an11:00 reminder of a future12:00 lunch, not confirmation it happened. Sources7/25/0 contain earlier dinner acceptances than the claimed next Sep30 dinner. Full support is refuted independently of any ambiguous causal reading.'),
 ('29','Verification',['0','3'],'Source0 establishes HongKong arrival. Source3 asks to meet/share photos later; it does not establish the answer assertion that they already met on Dec28. Correct core answer does not make all extras supported.'),
 ('22','Structured',['0','1','3','4'],'The unqualified target is ambiguous, but the added claim that the first Jaime discussion was Sep15 misses Jaime discussion in Source4 on Sep2. A full-support label is not justified for that extra claim.')]
cases=[]
for q,m,ids,note in specs:
    case=next(c for c,rs in key.items() if any(r['query_id']==q and r['method']==m for r in rs));p=e.read(e.RUN/'blind/cases'/f'{case}.json');r=final[case]
    cases.append(dict(query_id=q,method=m,case_id=case,question=p['question'],answer=p['answer'],same_model_final_grade={k:r[k] for k in ['task_verdict','support_verdict','rationale','decision_origin']},actual_source_documents=[x for x in p['actual_sources'] if str(x['id']) in ids],audit_note=note))
e.write(e.RUN/'judge_validity_audit.json',dict(status='source_refutable_same_model_positive_judgments',cases=cases,note='Source audit flags, not a replacement66-question gold-label set. Reader answers and judge verdicts are not edited.'))
target=e.read(e.RUN/'native_target_sensitivity.json');fields=Counter()
for r in target['disagreements']:
    for f in ['task_verdict','support_verdict','context_sufficiency']:
        if r['native'][f]!=r['primary'][f]:fields[f]+=1
e.write(e.RUN/'evaluation_validity.json',dict(status='invalid_primary_same_model_evaluation',trusted_full_66_effects_verified=False,same_model_final_cases=251,native_answer_free_sufficiency_rows=66,native_target_audit_completed=target['unique_cases'],native_target_audit_planned=target['expected_cases'],native_target_any_field_disagreements=target['disagreement_count'],native_target_field_disagreements=dict(fields),disagreement_is_not_error_rate=True,clear_source_audit_file='judge_validity_audit.json',distinct_evaluator_requested_model='agnes-3.0-pro',distinct_calibration_planned=8,distinct_calibration_requests_attempted=1,distinct_calibration_successful_responses=0,distinct_evaluator_blocker='HTTP403 insufficient_user_quota; no retry or further model calls',interpretation='All same-model task/support/refusal counts are observed unreliable automatic labels, NOT verified task correctness/support rates or trustworthy bounds on them. Latency, token usage, frozen input integrity and source-counterexample existence remain independently auditable.',research_decision='C: current evidence does not support a new algorithm direction; reliable full-cohort intervention effects remain unverified.'))
print('Evaluation validity failure recorded; no labels or inference outputs changed')
