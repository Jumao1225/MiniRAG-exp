"""Publish immutable masked cases and masked disagreements during generation."""
import time
from pathlib import Path
import qa_experiment as q

REVIEW=q.ROOT/'experiments/qa_blind_review_20261018'
def refresh():
    q.blind(partial=True)
    index=q.read(REVIEW/'index.json');cases=set(index['case_ids'])
    a={p.stem:q.read(p) for p in (REVIEW/'reviewer_A').glob('*.json')}
    b={p.stem:q.read(p) for p in (REVIEW/'reviewer_B').glob('*.json')}
    disputes=[]
    for c in sorted(set(a)&set(b)&cases):
        if (a[c]['task_verdict'],a[c]['support_verdict'])!=(b[c]['task_verdict'],b[c]['support_verdict']):
            disputes.append(c)
            q.write(REVIEW/'adjudication_input'/f'{c}.json',dict(case=q.read(REVIEW/'cases'/f'{c}.json'),review_A=a[c],review_B=b[c]))
    complete=index['complete'] and set(a)==set(b)==set(index['expected_case_ids'])
    q.write(REVIEW/'adjudication_index.json',dict(case_ids=disputes,complete=complete,reviewed_both=len(set(a)&set(b)),expected_unique_cases=index['expected_unique_cases']))
    print(f"review ready={len(cases)}/{index['expected_unique_cases']}, A={len(a)}, B={len(b)}, disagreements={len(disputes)}",flush=True)
    return complete

if __name__=='__main__':
    deadline=time.monotonic()+14400
    while time.monotonic()<deadline:
        if refresh():break
        time.sleep(20)
