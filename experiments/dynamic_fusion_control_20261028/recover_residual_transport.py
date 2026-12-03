"""One bounded pass over definite SSL failures, retaining original attempt namespace."""
import sys
sys.dont_write_bytecode = True
import execute_unified_quota as quota

original_configure = quota.runtime.configure

def configure(*args, **kwargs):
    original_configure(*args, **kwargs)
    app = quota.app
    original_read = app.runner.read
    run = quota.study.OUT
    plan_path = run / 'indexed_initial_plan.json'
    plan = original_read(plan_path)
    selected = []
    for job in plan['jobs']:
        digest = job['payload_sha256']
        if (run / job.get('response_subdir', 'responses') / (digest + '.json')).exists():
            continue
        path = run / 'attempts/indexed_initial_plan' / (digest + '.json')
        record = original_read(path)
        if record.get('status') != 'failed' or 'UNEXPECTED_EOF_WHILE_READING' not in record.get('error', ''):
            continue
        if app.runner.attempt_count(run, 'indexed_initial_plan.json', digest) >= 9:
            continue
        selected.append(job)
    app.ev.freeze(run / 'protocol_history/residual_transport_pass1.json', dict(
        selected_payloads=[j['payload_sha256'] for j in selected],
        source_sha256=app.runner.sha(__file__), original_plan_unchanged=True,
        original_attempt_namespace=True, total_cap=9, uncertain_requests_excluded=True))
    def read(path):
        value = original_read(path)
        if path == plan_path:
            value = dict(value, jobs=selected)
        return value
    app.runner.read = read
    original_dispatch = app.dispatch
    def dispatch(run, name):
        if name not in ('generation_plan.json', 'indexed_initial_plan.json'):
            raise RuntimeError('Residual transport pass complete; stop before format recovery audit')
        result = original_dispatch(run, name)
        if name == 'indexed_initial_plan.json':
            raise RuntimeError('Residual transport pass complete; stop before format recovery audit')
        return result
    app.dispatch = dispatch

if __name__ == '__main__':
    quota.runtime.configure = configure
    quota.main()
