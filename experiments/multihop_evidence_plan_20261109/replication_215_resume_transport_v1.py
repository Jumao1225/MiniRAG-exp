"""Resume only support requests whose original transport attempts failed."""
from evaluate import read, sha
import replication_215 as run
import selector_auto_v4 as api

request = api.request

def recover(kind, key, prompt, data):
    receipt = request(kind, key, prompt, data)
    if not kind.startswith('support_replication') or receipt['status'] != 'transport_error':
        return receipt
    # Give the original retry slot priority. Redispatch only after both slots failed.
    if kind == 'support_replication':
        return receipt
    fresh = request(kind + '_recovery', key, prompt, data)
    if fresh['status'] == 'transport_error':
        raise RuntimeError(f'Unresolved support transport for {key}; refusing to seal contexts.')
    return fresh

if __name__ == '__main__':
    assert not (run.OUT/'selection_seal.json').exists()
    run.auto.frozen(run.OUT/'transport_resume_protocol.json', dict(
        execution_protocol_sha256=sha(run.OUT/'execution_protocol.json'),
        adapter_sha256=sha(__file__),
        scope='Reuse returned replies; redispatch failed support retry slots with identical payload.'))
    api.request = recover
    run.main()
