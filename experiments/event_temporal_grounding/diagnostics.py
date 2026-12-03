"""Source-audit sensitivities and failure frequencies; offline, no new grades."""
from collections import Counter
import experiment as e

def main():
    rows=e.read(e.RUN/'per_query_results.json');suff=e.read(e.RUN/'context_sufficiency.json');smap={str(x['query_id']):x['context_sufficiency'] for x in suff}
    serialization=e.read(e.RUN/'serialization_audit.json')['outputs'];serial={(str(x['query_id']),x['method']):x['serialization'] for x in serialization}
    result=dict(sufficiency_distribution=dict(Counter(smap.values())),by_method={})
    for method in ['Original','Structured','Verification','Combined']:
        present=[r for r in rows if r['method']==method and r['review_available']]
        failed=[r for r in present if not r['task_correct']]
        sufficient=[r for r in present if smap.get(r['query_id'])=='sufficient']
        sufficient_failed=[r for r in sufficient if not r['task_correct']]
        sufficient_wrong=[r for r in sufficient_failed if r['task_verdict'] in ['incorrect','partial']]
        correct_partial=[r for r in present if r['task_correct'] and r['support_verdict']=='partially_supported']
        correct_nonfull=[r for r in present if r['task_correct'] and r['support_verdict']!='fully_supported']
        strict=[r for r in present if serial.get((r['query_id'],method))!='verbatim_final_section']
        result['by_method'][method]=dict(
            evaluated=len(present),task_not_correct=len(failed),independent_sufficient_evaluated=len(sufficient),
            sufficient_not_correct_query_ids=[r['query_id'] for r in sufficient_failed],
            sufficient_incorrect_or_partial_query_ids=[r['query_id'] for r in sufficient_wrong],
            sufficient_not_correct_issue_counts=dict(Counter(i for r in sufficient_failed for i in set(r['issues']))),
            correct_partial_query_ids=[r['query_id'] for r in correct_partial],
            correct_partial_issue_counts=dict(Counter(i for r in correct_partial for i in set(r['issues']))),
            correct_not_fully_supported_query_ids=[r['query_id'] for r in correct_nonfull],
            correct_not_fully_supported_issue_counts=dict(Counter(i for r in correct_nonfull for i in set(r['issues']))),
            strict_serialization=dict(evaluated=len(strict),unresolved=66-len(strict),task_correct=sum(r['task_correct'] for r in strict),fully_supported=sum(r['fully_supported'] for r in strict),joint=sum(r['joint'] for r in strict)),
            serialization_counts=dict(Counter(serial.get((r['query_id'],method),'unknown') for r in present)))
    # Exploratory operator-scope sensitivity: reference-designated focused
    # discussions do not remove the ambiguity of an unqualified reader query.
    strict_sq={q for q,v in smap.items() if v=='sufficient' and q!='22'}
    result['query_scope_sensitivity']=dict(excluded_query_ids=['22'],reason='Repeated Jaime/Cersei discussions: focused reference pair is clear, but the reader question does not identify that pair; preserve primary audit, report exclusion sensitivity only.',sufficient_denominator=len(strict_sq),by_method={})
    for method in ['Original','Structured','Verification','Combined']:
        rs=[r for r in rows if r['method']==method and r['review_available'] and r['query_id'] in strict_sq]
        legacy5=[r for r in rs if r['query_id'] in {'3','8','10','21','49'}]
        result['query_scope_sensitivity']['by_method'][method]=dict(sufficient_evaluated=len(rs),sufficient_not_correct=sum(not r['task_correct'] for r in rs),abstained_on_sufficient=sum(r['abstained'] for r in rs),historical_clear5_evaluated=len(legacy5),historical_clear5_correct=sum(r['task_correct'] for r in legacy5),historical_clear5_joint=sum(r['joint'] for r in legacy5))
    # Compare context assessments only; no model answer leaks into native audit.
    pilot=e.read(e.RUN/'context_sufficiency_raw_api.json') if (e.RUN/'context_sufficiency_raw_api.json').exists() else []
    result['pilot_sufficiency_disagreements']=[dict(query_id=str(x['query_id']),pilot=x['context_sufficiency'],primary=smap[str(x['query_id'])]) for x in pilot if str(x['query_id']) in smap and x['context_sufficiency']!=smap[str(x['query_id'])]]
    finals={r['case_id']:r for r in e.read(e.RUN/'final_reviews.json')};native=[]
    for path in (e.RUN/'native_evaluation').glob('reviewer_*/*.json'):
        for r in e.read(path):
            f=finals.get(r['case_id'])
            if f:native.append(dict(case_id=r['case_id'],receipt=str(path.relative_to(e.ROOT)),native_task=r['task_verdict'],primary_task=f['task_verdict'],native_support=r['support_verdict'],primary_support=f['support_verdict']))
    result['partial_native_quality_audit']=dict(reviews=len(native),unique_cases=len({r['case_id'] for r in native}),task_agreement=sum(r['native_task']==r['primary_task'] for r in native),support_agreement=sum(r['native_support']==r['primary_support'] for r in native),rows=native,note='Incomplete native batches, audit sensitivity only; not a random sample or human gold.')
    e.write(e.RUN/'diagnostics.json',result);print('Offline diagnostics saved; no scores created')

if __name__=='__main__':main()
