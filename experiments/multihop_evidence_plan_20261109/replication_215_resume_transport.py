"""Resume only support requests whose original transport attempts failed."""
import hashlib
import json

from evaluate import read, sha
import replication_215 as run
import selector_auto_v4 as api

request = api.request

def cached_request(kind, key, prompt, data):
    path = api.OUT / 'receipts' / kind / f'{key}.json'
    if path.exists():
        payload = dict(model=api.prior.CFG['MODEL_NAME'], temperature=0, max_tokens=api.CAP,
                       messages=[dict(role='system', content=prompt),
                                 dict(role='user', content=json.dumps(data, ensure_ascii=False))])
        digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if read(path)['payload_sha256'] != digest:
            key = f'{key}-{digest}'
    return request(kind, key, prompt, data)


def recover(kind, key, prompt, data):
    receipt = cached_request(kind, key, prompt, data)
    if not kind.startswith('support_replication') or receipt['status'] != 'transport_error':
        return receipt
    # Give the original retry slot priority. Redispatch only after both slots failed.
    if kind == 'support_replication':
        return receipt
    fresh = cached_request(kind + '_recovery', key, prompt, data)
    if fresh['status'] == 'transport_error':
        raise RuntimeError(f'Unresolved support transport for {key}; refusing to seal contexts.')
    return fresh

if __name__ == '__main__':
    assert not (run.OUT/'selection_seal.json').exists()
    run.auto.frozen(run.OUT/'transport_resume_protocol_v2.json', dict(
        execution_protocol_sha256=sha(run.OUT/'execution_protocol.json'),
        adapter_sha256=sha(__file__),
        scope='Reuse returned replies; redispatch failed support retry slots with identical payload.'))
    api.request = recover
    run.main()
