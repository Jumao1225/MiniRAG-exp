"""Single registered formatting/adjudication pass, excluding uncertain payloads."""
import sys
sys.dont_write_bytecode = True
import execute_unified_quota as quota
BLOCKED = {'e172649dcff7d1d2fb0ee32b628209e7e0deb89f178e42f7d01ba1767fa7e0cc',
           'f24a7f32ad82d23eb8792c8568e3a950e4e4b8eaf2daabf2805959d20d8531fa'}
original_configure = quota.runtime.configure

def configure(*args, **kwargs):
    original_configure(*args, **kwargs)
    app = quota.app
    run = quota.study.OUT
    path = run/'validation_repair_plan.json'
    original_read = app.runner.read
    plan = original_read(path)
    selected = [j for j in plan['jobs'] if j['payload_sha256'] not in BLOCKED]
    assert len(selected) == 1
    assert selected[0]['validation_recovery_round'] == 2
    assert all(j['payload']['model'] == 'agnes-2.5-flash' and j['payload']['temperature'] == 0 for j in selected)
    app.ev.freeze(run/'protocol_history/validation_review_pass2.json', dict(
        source_sha256=app.runner.sha(__file__), plan_sha256=app.runner.sha(path),
        selected_payloads=[j['payload_sha256'] for j in selected],
        blocked_payloads=sorted(BLOCKED), valid_labels_preserved=True, total_transport_cap=2,
        missing_receipt_policy='New registered validation payloads only; original uncertain requests remain untouched and are never resent.'))
    app.copy_exact(__file__, run/'source_snapshot/recover_validation_reviews_pass2.py')
    def read(p):
        value = original_read(p)
        return dict(value, jobs=selected) if p == path else value
    app.runner.read = read
    original_dispatch = app.dispatch
    def dispatch(run, name):
        if name == 'generation_plan.json':
            return original_dispatch(run, name)
        if name != 'indexed_initial_plan.json':
            raise RuntimeError('Unexpected stage in registered review pass')
        original_dispatch(run, 'validation_repair_plan.json')
        raise RuntimeError('Registered review pass complete; stop for audit')
    app.dispatch = dispatch

if __name__ == '__main__':
    quota.runtime.configure = configure
    quota.main()
