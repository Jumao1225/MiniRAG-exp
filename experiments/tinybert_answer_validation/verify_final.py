"""Check completed artifacts against immutable receipts and sealed judgments."""
from collections import Counter
import numpy as np
import qa_experiment as q

def main():
    run=q.RUN
    a=q.read(run/'answer_analysis.json'); rows=q.read(run/'per_query_answers.json')
    seal=q.read(run/'review_seal.json'); frozen=q.read(run/'final_reviews_MASKED.json')
    assert a['status']=='COMPLETE' and len(rows)==132 and len(frozen)==130
    assert len({(r['query_id'],r['method']) for r in rows})==132
    assert q.sha(run/'final_reviews_MASKED.json')==seal['final_reviews_sha256']
    for p,h in {**seal['reviewer_file_sha256'],**seal['masked_case_sha256']}.items():
        assert q.sha(q.ROOT/p)==h,p
    assert {r['method'] for r in rows}=={'Original','TinyBERT'}
    assert len({r['case_id'] for r in rows})==130
    reviews={r['case_id']:r for r in frozen}
    for r in rows:
        assert q.vh(r['answer'])==reviews[r['case_id']]['answer_sha256']
        assert r['task_correct']==int(reviews[r['case_id']]['task_verdict']=='correct')
        assert r['fully_supported_answer']==int(reviews[r['case_id']]['support_verdict']=='fully_supported')
    for s in a['summaries']:
        rr=[r for r in rows if r['method']==s['method'] and
            (s['group']=='all66' or (s['group']=='h1_incomplete30' and r['cohort'] in ['recovered24','still_incomplete6']) or r['cohort']==s['group'])]
        assert len(rr)==s['n']
        for k in ['F1','EM','task_correct','fully_supported_answer','correct_and_supported']:
            assert np.isclose(np.mean([r[k] for r in rr]),s[k]),(s['group'],k)
    for method,complete in [('Original',36),('TinyBERT',53)]:
        assert sum(r['Gold_complete'] for r in rows if r['method']==method)==complete
    cohorts=q.read(run/'cohorts.json')
    assert {k:len(v) for k,v in cohorts.items()}=={'recovered24':24,'degraded7':7,'still_incomplete6':6,'stable_complete29':29}
    assert Counter(r['finish_reason'] for r in rows)=={'stop':132}
    audit=q.read(run/'generation_audit.json'); assert audit['status']=='PASS_COMPLETE_GENERATION'
    assert a['calls']['successful_unique_new']==65 and a['provider_budget_sensitivity']['n']==61
    assert (q.BASE/'REPORT.md').is_file()
    outputs=['answer_analysis.json','per_query_answers.json','per_query_answers.csv','review_seal.json','final_reviews_MASKED.json','generation_audit.json','mechanism_annotations.json','scientific_interpretation.json']
    q.write(run/'final_validation.json',dict(status='PASS',logical_answers=132,unique_cases=130,
        output_sha256={p:q.sha(run/p) for p in outputs},report_sha256=q.sha(q.BASE/'REPORT.md'),
        scope='Integrity and arithmetic; does not turn semantic assessments into human ground truth.'))
    q.write(run/'execution_status.json',dict(status='COMPLETE',successful_unique_new_requests=65,
        logical_tinybert_answers=66,original_answers_reused=66,masked_double_review_unique_cases=130,
        adjudicated=seal['adjudicated_applied'],network_generation_remaining=0,strict_provider_budget_exceptions=5))
    print('PASS: 132 answer bindings, 130 double reviews, receipt hashes, summaries and report')

if __name__=='__main__':main()
