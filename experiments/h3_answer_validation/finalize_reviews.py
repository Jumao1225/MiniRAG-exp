"""Seal complete masked assessments before opening the method mapping."""
import run_generation as g

def main():
    run=g.RUN
    primary=g.read(run/'reviews/primary0.json')+g.read(run/'reviews/primary1.json')
    secondary=g.read(run/'reviews/secondary.json');ad=g.read(run/'reviews/adjudicated.json')
    pi={r['case_id']:r for r in primary};si={r['case_id']:r for r in secondary};ai={r['case_id']:r for r in ad}
    packets={p.stem:g.read(p) for p in (run/'blind/cases').glob('*.json')}
    assert len(primary)==len(pi)==len(secondary)==len(si)==len(packets)==325
    assert set(pi)==set(si)==set(packets)
    disagreements={c for c in pi if (pi[c]['task_verdict'],pi[c]['support_verdict'])!=(si[c]['task_verdict'],si[c]['support_verdict'])}
    assert set(ai)==disagreements,'Every nominal disagreement needs masked adjudication'
    rubric=g.read(run/'blind/rubric.json');final=[]
    for c in sorted(pi):
        chosen=ai[c] if c in disagreements else pi[c]
        assert chosen['task_verdict'] in rubric['task_verdict'] and chosen['support_verdict'] in rubric['support_verdict']
        assert chosen['rationale'].strip() and chosen['confidence'] in ['high','medium','low']
        final.append(dict(**chosen,payload_sha256=packets[c]['payload_sha256'],answer_sha256=packets[c]['answer_sha256'],
            decision_origin='masked_third_adjudication' if c in disagreements else 'two_masked_reviewers_agree'))
    g.write(run/'final_reviews_MASKED.json',final)
    g.write(run/'review_seal.json',dict(status='COMPLETE_MASKED_REVIEW',unique_cases=325,
        review_file_sha256={p.name:g.sha(p) for p in (run/'reviews').glob('*.json')},
        final_reviews_sha256=g.sha(run/'final_reviews_MASKED.json'),
        disagreements=len(disagreements),adjudicated=len(ai),
        review_protocol_sha256=g.sha(g.BASE/'PROTOCOL.md'),
        caveat='Independent model contexts, same model family; no human or external model adjudication. Content may reveal selection characteristics.'))
    print('Sealed 325 independently double-reviewed cases; disagreements:',len(disagreements))

if __name__=='__main__':main()
