"""Compare separately saved masked native target audits; never overwrite scores."""
from collections import defaultdict
import experiment as e
import service_evaluation as s

def main():
    base=e.RUN/'native_target_audit';manifest=e.read(base/'manifest.json');reviews={};errors=[]
    for item in manifest:
        try:
            rr=e.read(e.ROOT/item['output']);assert isinstance(rr,list) and len(rr)==len(item['case_ids']) and {r['case_id'] for r in rr}==set(item['case_ids'])
            local={}
            for r in rr:
                e.validate_review(r,r['case_id']);s.validate_sources(r,e.read(e.RUN/'blind/cases'/f"{r['case_id']}.json"));local[r['case_id']]=r
            assert not (set(local)&set(reviews));reviews.update(local)
        except Exception as exc:errors.append(dict(batch_id=item['batch_id'],error=type(exc).__name__+':'+str(exc)))
    key=e.read(e.RUN/'private_case_key.json');primary={r['case_id']:r for r in e.read(e.RUN/'final_reviews.json')} if (e.RUN/'final_reviews.json').exists() else {};logical=[];disagreements=[]
    for case,r in reviews.items():
        f=primary.get(case)
        if f and any(r[k]!=f[k] for k in ['task_verdict','support_verdict','context_sufficiency']):disagreements.append(dict(case_id=case,query_methods=[dict(query_id=x['query_id'],method=x['method']) for x in key[case]],native={k:r[k] for k in ['task_verdict','support_verdict','context_sufficiency','rationale']},primary={k:f[k] for k in ['task_verdict','support_verdict','context_sufficiency','rationale']}))
        for o in key[case]:logical.append(dict(query_id=str(o['query_id']),method=o['method'],case_id=case,**{k:r[k] for k in ['task_verdict','support_verdict','context_sufficiency','issues']}))
    old=e.read(e.OLD/'per_query_answers.json');cohorts=dict(legacy6={'3','8','10','21','22','49'},legacy21={str(r['query_id']) for r in old if r['method']=='TinyBERT' and r['task_verdict']=='correct' and r['support_verdict']=='partially_supported'},boundary={'38','39'})
    metrics={}
    for name,qs in cohorts.items():
        metrics[name]={}
        for m in ['Original','Structured','Verification','Combined']:
            rs=[r for r in logical if r['method']==m and r['query_id'] in qs]
            metrics[name][m]=dict(n=len(qs),evaluated=len(rs),correct=sum(r['task_verdict']=='correct' for r in rs),fully_supported=sum(r['support_verdict']=='fully_supported' for r in rs),joint=sum(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported' for r in rs))
    result=dict(unique_cases=len(reviews),expected_cases=sum(len(x['case_ids']) for x in manifest),errors=errors,metrics=metrics,disagreement_count=len(disagreements),disagreements=disagreements,logical_rows=logical,note='One separate masked native source review of selected diagnostic cases. Not representative full-cohort second scores, not human gold, not merged into primary scores.')
    e.write(e.RUN/'native_target_sensitivity.json',result);print('Native target reviews',len(reviews),'errors',len(errors),'primary disagreements',len(disagreements))

if __name__=='__main__':main()
