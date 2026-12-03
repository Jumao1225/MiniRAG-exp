"""Masked third-pass resolution; frozen labels are never inferred from missing calls."""
from collections import Counter
import json
from pathlib import Path
import experiment as e

FIELDS=['task_verdict','support_verdict','context_sufficiency','abstained','unwarranted_abstention']

def prepare():
    plan=e.read(e.RUN/'plan.json'); rev=e.read(e.RUN/'parsed_reviews.json');index={(r['case_id'],r['reviewer']):r for r in rev}
    cases=e.read(e.RUN/'private_case_key.json');agreed=[];jobs=[];missing=[]
    for case in cases:
        a=index.get((case,'A'));b=index.get((case,'B'))
        if not a or not b or any('parse_error' in r for r in [a,b]): missing.append(case);continue
        try:
            e.validate_review(a,case);e.validate_review(b,case)
        except Exception:missing.append(case);continue
        if all(a.get(f)==b.get(f) for f in FIELDS) and set(a['issues'])==set(b['issues']):
            rr=dict(a);rr['decision_origin']='two_masked_reviewers_agree';rr['reviewer_B']=b;agreed.append(rr)
        else:
            packet=e.read(e.RUN/'blind/cases'/f'{case}.json')
            data=dict(packet=packet,review_A={k:v for k,v in a.items() if k not in ['reviewer','receipt']},review_B={k:v for k,v in b.items() if k not in ['reviewer','receipt']})
            system='Resolve disagreements independently using the original evidence. Reviewer comments can be wrong. Inspect all actual sources and alternative evidence. Do not vote or average; give the evidence-based verdict. '+plan['judge_common']
            payload=dict(model=plan['model'],temperature=0,max_tokens=2048,messages=[dict(role='system',content=system),dict(role='user',content=json.dumps(data,ensure_ascii=False))])
            jobs.append(dict(case_id=case,reviewer='C',payload=payload,payload_sha256=e.vh(payload)))
    e.write(e.RUN/'agreed_reviews.json',agreed);e.write(e.RUN/'adjudication_plan.json',jobs)
    e.write(e.RUN/'review_status.json',dict(unique_cases=len(cases),agreed=len(agreed),disagreed=len(jobs),missing=missing))
    print('agreement',len(agreed),'disagreement',len(jobs),'missing',len(missing))
    return jobs

def collect():
    final=e.read(e.RUN/'agreed_reviews.json');missing=[]
    for j in e.read(e.RUN/'adjudication_plan.json'):
        p=e.RUN/'adjudication'/f"{j['payload_sha256']}.json"
        if not p.exists():missing.append(j['case_id']);continue
        try:
            rec=e.read(p);assert rec['status']=='returned' and rec['finish_reason']=='stop'
            r=e.validate_review(e.parse_json(rec['text']),j['case_id'])
            r.update(decision_origin='masked_third_adjudication',receipt=str(p.relative_to(e.ROOT)));final.append(r)
        except Exception as exc:missing.append(dict(case_id=j['case_id'],error=type(exc).__name__))
    e.write(e.RUN/'final_reviews.json',final)
    print('Final',len(final),'unresolved',missing)
    flags=[]
    for r in final:
        packet=e.read(e.RUN/'blind/cases'/f"{r['case_id']}.json");sources={x['id']:x['content'] for x in packet['actual_sources']}
        invalid_ids=[str(x) for x in r.get('source_ids',[]) if str(x) not in sources]
        invalid_quotes=[]
        for w in r.get('witnesses',[]):
            q=w.get('quote','');sid=str(w.get('source_id',''))
            if sid not in sources or q not in sources[sid]:invalid_quotes.append(w)
        if invalid_ids or invalid_quotes:flags.append(dict(case_id=r['case_id'],invalid_source_ids=invalid_ids,nonexact_quotes=invalid_quotes))
    e.write(e.RUN/'citation_audit_flags.json',flags)
    print('Citation trace flags',len(flags),'(nonexact quotes require source audit, not automatic score rejection)')

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['prepare','run','collect']);args=ap.parse_args()
    e.check_frozen(e.read(e.RUN/'plan.json'))
    if args.mode=='prepare':prepare()
    elif args.mode=='run':
        jobs=prepare();e.dispatch(jobs,'adjudication',e.read(e.RUN/'plan.json'));collect()
    else:collect()
