"""Blind agreement and adjudication queue; never open the method key."""
from collections import Counter
import run_generation as g

def main():
    run=g.RUN
    primary=[]
    for name in ['primary0','primary1']:
        p=run/'reviews'/f'{name}.json'
        if p.exists():primary+=g.read(p)
    pi={r['case_id']:r for r in primary};assert len(pi)==len(primary)
    sp=run/'reviews/secondary.json';secondary=g.read(sp) if sp.exists() else []
    si={r['case_id']:r for r in secondary};assert len(si)==len(secondary)
    ap=run/'reviews/adjudicated.json';ad=g.read(ap) if ap.exists() else []
    ai={r['case_id']:r for r in ad};assert len(ai)==len(ad)
    both=sorted(set(pi)&set(si));queue=[]
    for case in both:
        a,b=pi[case],si[case]
        if a['task_verdict']!=b['task_verdict'] or a['support_verdict']!=b['support_verdict']:
            if case not in ai:queue.append(dict(case_id=case,review_A=a,review_B=b))
    g.write(run/'blind/adjudication_queue.json',queue)
    status=dict(primary=len(pi),secondary=len(si),overlap=len(both),adjudicated=len(ai),pending_disagreements=len(queue),
        task_exact_agreement=sum(pi[c]['task_verdict']==si[c]['task_verdict'] for c in both),
        support_exact_agreement=sum(pi[c]['support_verdict']==si[c]['support_verdict'] for c in both),
        task_binary_agreement=sum((pi[c]['task_verdict']=='correct')==(si[c]['task_verdict']=='correct') for c in both),
        support_binary_agreement=sum((pi[c]['support_verdict']=='fully_supported')==(si[c]['support_verdict']=='fully_supported') for c in both))
    g.write(run/'review_progress.json',status);print(status)

if __name__=='__main__':main()
