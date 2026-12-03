"""Complete unanswered/invalid review subtasks; then masked source adjudication."""
import argparse
from collections import defaultdict
import json
import experiment as e
import native_evaluation as n
import service_evaluation as s
from paced_runner import paced

def individual_payload(packet,system,plan):
    return dict(model=plan['model'],temperature=0,max_tokens=4096,messages=[dict(role='system',content=system+' Return one JSON OBJECT for this exact case_id, with ALL required fields. Use short CONTIGUOUS literal substrings of actual source content as witnesses, copying Unicode punctuation exactly. Do not put Time headers into quotes; put dates in rationale. Never concatenate a date header with a nonadjacent speaker line. Re-extract witnesses from actual sources, do not copy possibly erroneous reviewer quotations.'),dict(role='user',content=json.dumps(packet,ensure_ascii=False))])

def prepare_missing():
    s.collect();plan=e.read(e.RUN/'plan.json');parsed=e.read(e.RUN/'parsed_reviews.json');done={(r['case_id'],r['reviewer']) for r in parsed};jobs=[]
    for case in e.read(e.RUN/'private_case_key.json'):
        for reviewer in ['A','B']:
            if (case,reviewer) in done:continue
            packet=e.read(e.RUN/'blind/cases'/f'{case}.json')
            payload=individual_payload(packet,e.JUDGE_VARIANTS[reviewer]+e.JUDGE_COMMON+n.CLARIFY,plan)
            jobs.append(dict(case_id=case,reviewer=reviewer,payload=payload,payload_sha256=e.vh(payload)))
    target=e.RUN/'review_completion_plan.json'
    if target.exists():assert e.read(target)==jobs,'Do not replace dispatched completion plan'
    else:e.write(target,jobs)
    print('Individual unanswered/invalid review subtasks',len(jobs),flush=True)

def collect_missing():
    s.collect();parsed=e.read(e.RUN/'parsed_reviews.json');done={(r['case_id'],r['reviewer']) for r in parsed};errors=[]
    for j in e.read(e.RUN/'review_completion_plan.json'):
        if (j['case_id'],j['reviewer']) in done:continue
        p=e.RUN/'review_completion'/f"{j['payload_sha256']}.json"
        try:
            rec=e.read(p);assert rec['status']=='returned' and rec['finish_reason']=='stop'
            r=e.parse_json(rec['text']);e.validate_review(r,j['case_id']);s.validate_sources(r,e.read(e.RUN/'blind/cases'/f"{j['case_id']}.json"))
            parsed.append(dict(r,reviewer=j['reviewer'],receipt=str(p.relative_to(e.ROOT)),evaluation_engine='stateless_service_masked_single_completion'));done.add((j['case_id'],j['reviewer']))
        except Exception as exc:errors.append(dict(case_id=j['case_id'],reviewer=j['reviewer'],error=type(exc).__name__+':'+str(exc)))
    e.write(e.RUN/'parsed_reviews.json',parsed);e.write(e.RUN/'review_completion_status.json',dict(valid_reviews=len(parsed),errors=errors));print('Valid reviews',len(parsed),'completion errors',len(errors),flush=True)

def prepare_adjudication():
    collect_missing();plan=e.read(e.RUN/'plan.json');by=defaultdict(dict)
    for r in e.read(e.RUN/'parsed_reviews.json'):by[r['case_id']][r['reviewer']]=r
    agreed=[];jobs=[];fields=['task_verdict','support_verdict','context_sufficiency','abstained','unwarranted_abstention']
    for case in e.read(e.RUN/'private_case_key.json'):
        rs=by[case];a=rs.get('A');b=rs.get('B')
        if a and b and all(a[f]==b[f] for f in fields) and set(a['issues'])==set(b['issues']):agreed.append(dict(a,decision_origin='two_masked_stateless_service_reviewers_agree',reviewer_B=b));continue
        packet=dict(packet=e.read(e.RUN/'blind/cases'/f'{case}.json'),reviews=rs,instruction='Resolve from raw sources, not votes. Comments may be wrong. Missing reviews reflect invalid/unreturned subtasks, not verdicts.')
        payload=individual_payload(packet,'You are a fresh masked adjudicator. '+e.JUDGE_COMMON+n.CLARIFY,plan)
        jobs.append(dict(case_id=case,reviewer='C',payload=payload,payload_sha256=e.vh(payload)))
    e.write(e.RUN/'service_agreed_reviews.json',agreed)
    target=e.RUN/'service_adjudication_plan.json'
    if target.exists():assert e.read(target)==jobs
    else:e.write(target,jobs)
    print('Agreed',len(agreed),'adjudication subtasks',len(jobs),flush=True)

def finalize():
    final=e.read(e.RUN/'service_agreed_reviews.json');errors=[]
    for j in e.read(e.RUN/'service_adjudication_plan.json'):
        p=e.RUN/'service_adjudication'/f"{j['payload_sha256']}.json"
        try:
            rec=e.read(p);assert rec['status']=='returned' and rec['finish_reason']=='stop'
            r=e.parse_json(rec['text']);e.validate_review(r,j['case_id']);s.validate_sources(r,e.read(e.RUN/'blind/cases'/f"{j['case_id']}.json"))
            final.append(dict(r,decision_origin='third_masked_stateless_service_adjudication',receipt=str(p.relative_to(e.ROOT))))
        except Exception as exc:errors.append(dict(case_id=j['case_id'],error=type(exc).__name__+':'+str(exc)))
    e.write(e.RUN/'final_reviews.json',final);e.write(e.RUN/'service_final_status.json',dict(final_reviews=len(final),expected_cases=len(e.read(e.RUN/'private_case_key.json')),errors=errors));print('Final reviews',len(final),'unresolved',len(errors),flush=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare_missing','missing','collect_missing','prepare_adjudication','adjudicate','finalize']);args=ap.parse_args();plan=e.read(e.RUN/'plan.json');e.check_frozen(plan)
    if args.stage=='missing':
        try:paced(e.read(e.RUN/'review_completion_plan.json'),'review_completion',plan)
        finally:collect_missing()
    elif args.stage=='adjudicate':
        try:paced(e.read(e.RUN/'service_adjudication_plan.json'),'service_adjudication',plan)
        finally:finalize()
    else:globals()[args.stage]()

if __name__=='__main__':main()
