"""Freeze, run and summarize a fresh, blind paired reader experiment."""
import argparse
import copy
from pathlib import Path
import random
import sys

from select_turns import BASE, ROOT, LI, OUT, METHODS, read, sha, write

LEGACY = ROOT / 'experiments/full_lihua_acc_20261021'
sys.path.insert(0, str(LEGACY))
import evaluation as ev
import experiment as runner

RUN = BASE / 'runs/paired_v1'
TEMPLATE = LI / 'source_scope_acc_v1/generation_plan.json'


def verify_selection():
    seal = read(OUT / 'seal.json')
    for section, root in [('code_and_inputs', ROOT), ('outputs', OUT)]:
        assert all(sha(root / path) == digest for path, digest in seal[section].items())


def protocol(run):
    data = read(run / 'protocol.json')
    assert data['model'] == runner.MODEL and data['provider'] == runner.PROVIDER
    assert all(sha(ROOT / path) == digest for path, digest in data['protected'].items())
    for path, digest in data['frozen_run_inputs'].items():
        assert sha(run / path) == digest
    return data


def prepare():
    if (RUN / 'protocol.json').exists():
        protocol(RUN)
        return
    verify_selection()
    sample = read(OUT / 'sample.json')['sample']
    templates = {str(j['query_id']):j['payload'] for j in read(TEMPLATE)['jobs']
                 if j['method'] == 'StrictScope'}
    rng = random.Random(20261109)
    queries, jobs = [], []
    frozen = {}
    RUN.mkdir(parents=True, exist_ok=True)
    for qid in sample:
        row = read(OUT / 'contexts' / f'{qid}.json')
        cp = RUN / 'contexts' / f'{qid}.json'
        ev.freeze(cp, row)
        frozen[cp.relative_to(RUN).as_posix()] = sha(cp)
        queries.append(dict(id=qid, question=row['question'], type=row['type']))
        old = read(LI / 'source_scope_acc_v1/contexts' / f'{qid}.json')['methods']['StrictScope']['context']
        methods = list(METHODS)
        rng.shuffle(methods)
        for method in methods:
            payload = copy.deepcopy(templates[qid])
            assert payload['model'] == runner.MODEL and payload['temperature'] == 0
            assert payload['max_tokens'] == 4096
            assert payload['messages'][0]['content'].count(old) == 1
            value = row['methods'][method]
            payload['messages'][0]['content'] = payload['messages'][0]['content'].replace(
                old, value['context'], 1)
            assert ev.token_estimate(payload) == value['prompt_tokens'] <= row['budget']
            jobs.append(dict(kind='generation', query_id=qid, method=method,
                             payload=payload, payload_sha256=ev.digest(payload),
                             context_path=cp.relative_to(RUN).as_posix()))
    ev.freeze(RUN/'queries.json', queries)
    frozen['queries.json'] = sha(RUN/'queries.json')
    protected = [Path(__file__), OUT/'seal.json', OUT/'sample.json', TEMPLATE,
                 LEGACY/'experiment.py', LEGACY/'evaluation.py',
                 ROOT/'experiments/qa_blind_review_20261018/rubric.json']
    data = dict(model=runner.MODEL, provider=runner.PROVIDER, methods=list(METHODS),
                sample=sample, order_seed=20261109, output_cap=4096, temperature=0,
                review='Fresh blinded A/B with adjudication and exact source-witness checks',
                protected={p.relative_to(ROOT).as_posix():sha(p) for p in protected},
                frozen_run_inputs=frozen)
    ev.freeze(RUN/'protocol.json', data)
    ev.freeze(RUN/'generation_plan.json', dict(jobs=jobs, model=runner.MODEL, provider=runner.PROVIDER,
                                             protocol_sha256=sha(RUN/'protocol.json')))
    ev.freeze(RUN/'generation_plan_seal.json', dict(sha256=sha(RUN/'generation_plan.json')))
    print(f'Frozen {len(sample)} pairs, {len(jobs)} fresh generation jobs.', flush=True)


def dispatch(name):
    path = RUN/name
    if name != 'generation_plan.json':
        data = read(path)
        data.update(model=runner.MODEL, provider=runner.PROVIDER,
                    protocol_sha256=sha(RUN/'protocol.json'))
        write(path, data)
    if read(path)['jobs']:
        runner.dispatch(RUN, name, send=True, rate_retries=0, request_interval=6)


def finish(result):
    rows = {(r['query_id'], r['method']): r['rating'] for r in result['rows']}
    summary = dict(status=result['status'], expected_pairs=len(rows)//2,
                   complete_pairs=len(result['paired_resolved_query_ids']),
                   groups=result['groups']['all'], contrasts={})
    for metric in ('acc', 'joint'):
        wins, losses = [], []
        for qid in result['paired_resolved_query_ids']:
            old, new = [rows[qid, method]['rating'] for method in METHODS]
            def positive(r):
                return r['task_verdict'] == 'correct' and (
                    metric == 'acc' or r['support_verdict'] == 'fully_supported')
            if positive(new) and not positive(old):
                wins.append(qid)
            if positive(old) and not positive(new):
                losses.append(qid)
        summary['contrasts'][metric] = dict(improved=wins, degraded=losses)
    write(RUN/'paired_summary.json', summary)
    print(summary, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--send', action='store_true')
    args = parser.parse_args()
    prepare()
    if not args.send:
        return
    runner.protocol = protocol
    assert sha(RUN/'generation_plan.json') == read(RUN/'generation_plan_seal.json')['sha256']
    # Keep the review rubric fixed; provide output room for exact citations.
    base_payload = ev.review_payload

    def review_payload(*args, **kwargs):
        payload = base_payload(*args, **kwargs)
        payload['max_tokens'] = 8192
        return payload

    ev.review_payload = review_payload
    try:
        dispatch('generation_plan.json')
    except runner.StageIncompleteError:
        pass
    if not list((RUN/'responses').glob('*.json')):
        raise RuntimeError('No valid generation receipts; do not send review requests.')
    ev.prepare_review(RUN)
    try:
        dispatch('review_plan.json')
    except runner.StageIncompleteError:
        pass
    ev.summarize(RUN)
    try:
        dispatch('adjudication_plan.json')
    except runner.StageIncompleteError:
        pass
    finish(ev.summarize(RUN))


if __name__ == '__main__':
    main()
