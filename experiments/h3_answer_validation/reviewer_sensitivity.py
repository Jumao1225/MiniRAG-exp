"""Post-seal reviewer sensitivity; no outcome-driven label changes."""
import run_generation as g

def main():
    assert g.read(g.RUN/'review_seal.json')['status']=='COMPLETE_MASKED_REVIEW'
    rows=g.read(g.RUN/'per_query_answers.json')
    sources={name:{r['case_id']:r for r in rr} for name,rr in [
        ('primary',g.read(g.RUN/'reviews/primary0.json')+g.read(g.RUN/'reviews/primary1.json')),
        ('secondary',g.read(g.RUN/'reviews/secondary.json'))]}
    out=[]
    for subset in ['all_66','h1_loss_30']:
        for method in ['Original','Global','Adaptive','MMR','Coverage']:
            rr=[r for r in rows if r['method']==method and (subset=='all_66' or r['h2_cohort'])]
            for reviewer,idx in sources.items():
                labels=[idx[r['case_id']] for r in rr]
                out.append(dict(subset=subset,method=method,reviewer=reviewer,n=len(rr),
                    task_correct=sum(r['task_verdict']=='correct' for r in labels)/len(rr),
                    fully_supported=sum(r['support_verdict']=='fully_supported' for r in labels)/len(rr),
                    correct_and_supported=sum(r['task_verdict']=='correct' and r['support_verdict']=='fully_supported' for r in labels)/len(rr)))
    g.write(g.RUN/'reviewer_sensitivity.json',dict(
        note='Same-family independent contexts; descriptive sensitivity, not independent human gold or confirmatory tests.',summaries=out))

if __name__=='__main__': main()
