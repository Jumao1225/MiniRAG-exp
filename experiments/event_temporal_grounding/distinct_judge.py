"""Distinct service-identifier masked judgment, conditional on source calibration."""
import argparse
import copy
import json
import experiment as e
import native_evaluation as n
import service_evaluation as s
import paced_runner as p

MODEL='agnes-3.0-pro'
ORIGINAL_CLIENT=e.Client

class EvaluationClient(ORIGINAL_CLIENT):
    def __init__(self,plan):
        generation=e.read(e.RUN/'plan.json')
        super().__init__(generation) # existing provider/key config verified unchanged
        assert plan['provider']==generation['provider'] and plan['model']==MODEL
        assert MODEL in {r['id'] for r in e.read(e.RUN/'service_model_inventory.json')['models']}
        self.plan=plan # intentional distinct EVALUATOR, not a reader substitution

def prepare():
    generation=e.read(e.RUN/'plan.json');e.check_frozen(generation);key=e.read(e.RUN/'private_case_key.json');jobs=[]
    system=e.JUDGE_COMMON+n.CLARIFY+''' Return ONE JSON object for the exact case_id.
Use 1-4 SHORT contiguous actual-source clauses as witnesses, copying punctuation.
Do not concatenate timestamp headers with later speaker lines; put dates in
rationale. Check every material answer assertion, including claims of completed
events, next/first/never/none, and explanatory clauses that negate the query.
The source set, not the answer's own narrative, determines what is supported.
Reference text can be wrong. Do not simply match an opening Yes/No.
'''
    for case in key:
        packet=e.read(e.RUN/'blind/cases'/f'{case}.json')
        payload=dict(model=MODEL,temperature=0,max_tokens=4096,messages=[dict(role='system',content=system),dict(role='user',content=json.dumps(packet,ensure_ascii=False))])
        jobs.append(dict(case_id=case,reviewer='E',payload=payload,payload_sha256=e.vh(payload)))
    pairs=[('3','Structured'),('10','Verification'),('49','Combined'),('29','Verification'),('8','Original'),('21','Original'),('26','Original'),('33','Original')]
    calibration=[]
    for q,m in pairs:
        case=next(c for c,rs in key.items() if any(r['query_id']==q and r['method']==m for r in rs));calibration.append(case)
    plan=dict(provider=generation['provider'],model=MODEL,generation_model=generation['model'],generation_plan_sha256=e.sha(e.RUN/'plan.json'),code_sha256=e.sha(__file__),addendum_sha256=e.sha(e.BASE/'DISTINCT_JUDGE_ADDENDUM.md'),jobs=jobs,calibration_case_ids=calibration)
    path=e.RUN/'distinct_judge_plan.json'
    if path.exists():assert e.read(path)==plan
    else:e.write(path,plan)
    print('Distinct judge frozen:',len(jobs),'cases;',len(calibration),'calibration cases',flush=True)

def collect():
    plan=e.read(e.RUN/'distinct_judge_plan.json');rows=[];errors=[]
    for j in plan['jobs']:
        path=e.RUN/'distinct_reviews'/f"{j['payload_sha256']}.json"
        if not path.exists():continue
        try:
            rec=e.read(path);assert rec['status']=='returned' and rec['reported_model']==MODEL and rec['finish_reason']=='stop'
            r=e.parse_json(rec['text']);e.validate_review(r,j['case_id']);s.validate_sources(r,e.read(e.RUN/'blind/cases'/f"{j['case_id']}.json"))
            rows.append(dict(r,reviewer='E',receipt=str(path.relative_to(e.ROOT)),evaluation_engine='distinct_service_identifier_single_case',reported_model=MODEL))
        except Exception as exc:errors.append(dict(case_id=j['case_id'],error=type(exc).__name__+':'+str(exc)))
    e.write(e.RUN/'distinct_parsed_reviews.json',rows);e.write(e.RUN/'distinct_judge_status.json',dict(valid_reviews=len(rows),errors=errors));print('Distinct valid reviews',len(rows),'errors',len(errors),flush=True)

def run(stage):
    plan=e.read(e.RUN/'distinct_judge_plan.json');assert e.sha(__file__)==plan['code_sha256'];assert e.sha(e.BASE/'DISTINCT_JUDGE_ADDENDUM.md')==plan['addendum_sha256']
    jobs=plan['jobs']
    if stage=='calibrate':jobs=[j for j in jobs if j['case_id'] in plan['calibration_case_ids']]
    else:assert e.read(e.RUN/'distinct_calibration_decision.json')['proceed_full_plan'] is True
    p.e.Client=EvaluationClient
    try:p.paced(jobs,'distinct_reviews',plan)
    finally:collect()

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','calibrate','full','collect']);args=ap.parse_args()
    if args.stage=='prepare':prepare()
    elif args.stage=='collect':collect()
    else:run(args.stage)
