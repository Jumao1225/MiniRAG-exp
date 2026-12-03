"""Verify actual sealed requests before sending; no provider calls."""
import copy,json
import unified_acc as study
app=study.app


def main():
    study.configure(use_cache=False);run=study.OUT;app.protocol(run)
    plan=app.ev.read(run/'generation_plan.json');queries=app.ev.read(run/'queries.json')
    app.validator.check_scope(queries,plan['jobs'],study.METHODS)
    old={j['query_id']:j for j in app.ev.read(study.SOURCE/'generation_plan.json')['jobs'] if j['method']=='StrictScope'}
    dataset=app.ev.read(study.ROOT/'dataset/LiHua-World/qa/query_set.json');unique={}
    for j in plan['jobs']:
        qid=j['query_id'];row=app.ev.read(run/j['context_path']);m=row['methods'][j['method']]
        assert row['question']==dataset[qid]['question'] and row['type']==dataset[qid]['type']
        prior=app.ev.read(study.SOURCE/'contexts'/(qid+'.json'))['methods']['StrictScope']['context']
        expected=copy.deepcopy(old[qid]['payload']);expected['messages'][0]['content']=expected['messages'][0]['content'].replace(prior,m['context'],1)
        assert j['payload']==expected and j['payload_sha256']==app.ev.digest(expected)
        assert app.ev.token_estimate(expected)==m['prompt_tokens']<=row['budget']
        unique[j['payload_sha256']]=j
    assert len(unique)==app.ev.read(run/'preflight.json')['new_generation_unique']
    result=dict(status='PASS_ACTUAL_REQUEST_PLAN',queries=637,methods=list(study.METHODS),logical_jobs=len(plan['jobs']),
        unique_generation_requests=len(unique),same_model_prompt_and_parameters=True,all637_budgets_verified=True,remote_calls=0)
    app.ev.write(run/'reader_plan_verification.json',result);print(json.dumps(result))


if __name__=='__main__':main()
