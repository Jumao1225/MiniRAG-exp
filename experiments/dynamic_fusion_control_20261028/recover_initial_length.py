"""Registered definite-length review recovery only; generation remains frozen."""
import copy
import sys
sys.dont_write_bytecode = True
import execute_unified_quota as quota

original_configure = quota.runtime.configure

def configure(*args, **kwargs):
    original_configure(*args, **kwargs)
    app = quota.app
    run = quota.study.OUT
    quota.runtime.initial_length_recovery(run)
    index = app.ev.read(run / 'review_repair_index.json')
    jobs = []
    for history in index.values():
        if len(history) < 2:
            continue
        previous, last = history[-2:]
        path = run / 'attempts/indexed_initial_plan' / (previous['payload_sha256'] + '.json')
        if not path.exists() or app.ev.read(path).get('finish_reason') != 'length':
            continue
        assert last['payload']['max_tokens'] == 16384
        before = copy.deepcopy(previous['payload'])
        before['max_tokens'] = 16384
        assert before == last['payload']
        jobs.append(last)
    assert len(jobs) == 1, 'Expected exactly one registered length recovery'
    app.ev.freeze(run / 'initial_length_recovery_plan.json', dict(
        model=app.runner.MODEL, provider=app.runner.PROVIDER,
        protocol_sha256=app.runner.sha(run/'protocol.json'), jobs=jobs))
    app.copy_exact(__file__, run/'source_snapshot/recover_initial_length.py')
    original_dispatch = app.dispatch
    def dispatch(run, name):
        if name == 'generation_plan.json':
            return original_dispatch(run, name)
        if name != 'indexed_initial_plan.json':
            raise RuntimeError('Unexpected stage in length-only recovery')
        original_dispatch(run, 'initial_length_recovery_plan.json')
        raise RuntimeError('Registered length pass complete; stop for rating audit')
    app.dispatch = dispatch

if __name__ == '__main__':
    quota.runtime.configure = configure
    quota.main()
