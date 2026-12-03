"""Fresh-process uncached verification of the full three-arm source-scope trial."""
import sys
sys.dont_write_bytecode=True
import source_scope_acc as trial


if __name__=='__main__':
    trial.configure(use_cache=False)
    trial.app.indexed.install_decoder()
    trial.app.validator.verify(trial.OUT,methods=trial.METHODS)
    run=trial.OUT;app=trial.app
    cohort=set(app.ev.read(run/'protocol.json')['cohort_qids'])
    private=app.ev.read(run/'private_review_key.json')
    initial=app.ev.read(run/'indexed_initial_plan.json')['jobs']
    initial_cases={j['case_id'] for j in initial}
    for case,info in private.items():
        packet=app.ev.read(run/'masked_review/cases'/(case+'.json'))
        affected=[j for j in info['logical_jobs'] if j['query_id'] in cohort]
        if affected:
            assert len(affected)==len(info['logical_jobs'])
            assert trial.ROUND in packet['caution']
            assert case in initial_cases
        else:assert trial.ROUND not in packet['caution']
    jobs=app.ev.read(run/'generation_plan.json')['jobs']
    reused=app.ev.read(run/'generation_reuse_manifest.json')['rows']
    assert not any(r['qid'] in cohort for r in reused)
    fresh=[]
    for j in jobs:
        if j['query_id'] not in cohort:continue
        rec=app.ev.valid_receipt(run/'responses'/(j['payload_sha256']+'.json'),j)
        assert rec is not None and rec.get('started_utc')
        assert rec['method']==j['method'] and rec['query_id']==j['query_id']
        fresh.append(j['payload_sha256'])
    app.ev.write(run/'prospective_design_verification.json',dict(status='PASS_PROSPECTIVE_SOURCE_SCOPE_DESIGN',
        fresh_generation_requests=len(set(fresh)),cohort_n=len(cohort),
        current_baseline_regenerated=True,changed_cases_fresh_review_namespace=True,
        cohort_no_cached_generation_or_review=True,decoder_sha256=app.runner.sha(app.LEGACY/'indexed_witnesses.py')))
    print('PASS_PROSPECTIVE_SOURCE_SCOPE_DESIGN',flush=True)
