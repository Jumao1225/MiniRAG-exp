"""Offline cached-evidence diagnostic. No network requests or answer generation."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
RANKS = ROOT / 'experiments/research_direction/mechanism_validation/runs/v1/rankings.json'
SHARED = ROOT / 'experiments/h3_selectors/runs/v1/shared.json'
CONTEXTS = ROOT / 'experiments/tinybert_answer_validation/runs/v1/contexts.json'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def prepare(args):
    target = args.run / 'plan.json'
    if target.exists():
        raise ValueError('Plan already exists; use a different run directory.')
    ranks, texts, contexts = read(RANKS), read(SHARED)['texts'], read(CONTEXTS)
    qids = args.qids.split(',') if args.qids else sorted(contexts, key=int)
    if len(qids) != len(set(qids)) or any(q not in contexts for q in qids):
        raise ValueError('Unknown or duplicate query IDs')
    jobs = []
    for qid in qids:
        ctx = contexts[qid]
        ordered = sorted(ranks[qid]['tinybert'], key=lambda c: (-ranks[qid]['tinybert'][c], c))
        # Always include every frozen B1 chunk, even when top-k is small.
        ids = list(dict.fromkeys(ordered[:args.top_k] + ctx['selected_chunk_ids']))
        for cid in ids:
            payload = dict(question=ctx['question'], chunk_id=cid, evidence=texts[cid])
            jobs.append(dict(job_id=f'{qid}:{cid}', query_id=qid,
                             baseline_selected=cid in ctx['selected_chunk_ids'],
                             tinybert_rank=ordered.index(cid)+1,
                             payload=payload, payload_sha256=digest(payload)))
    plan = dict(version=1, stage='OFFLINE_CANDIDATE_DIAGNOSTIC',
                scope='Cached Multi questions; not full637 or a B3 answer-quality experiment',
                sources={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in (RANKS, SHARED, CONTEXTS)},
                query_ids=qids, jobs=jobs)
    write(target, plan)
    with (args.run / 'requests.jsonl').open('w', encoding='utf-8') as out:
        for job in jobs:
            # Do not expose baseline membership, Gold, reference answers or rank to judge.
            out.write(json.dumps({k: job[k] for k in ('job_id', 'payload', 'payload_sha256')}, ensure_ascii=False)+'\n')
    print(f'Prepared {len(qids)} questions, {len(jobs)} evidence jobs. No API calls.')


def summarize(args):
    plan = read(args.run / 'plan.json')
    expected = {j['job_id']: j for j in plan['jobs']}
    results = {}
    for line in args.decisions.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        jid = row['job_id']
        if jid not in expected or jid in results:
            raise ValueError(f'Unknown or duplicate job: {jid}')
        if row['payload_sha256'] != expected[jid]['payload_sha256']:
            raise ValueError(f'Payload mismatch: {jid}')
        if row['verdict'] not in ('support', 'contradiction', 'insufficient'):
            raise ValueError(f'Invalid verdict: {jid}')
        if not isinstance(row.get('reason'), str) or not row['reason'].strip():
            raise ValueError(f'Missing reason: {jid}')
        results[jid] = row
    counts = {v: 0 for v in ('support', 'contradiction', 'insufficient')}
    review = []
    for jid, row in results.items():
        counts[row['verdict']] += 1
        job = expected[jid]
        if (job['baseline_selected'] and row['verdict'] != 'support') or (not job['baseline_selected'] and row['verdict'] == 'support'):
            review.append(dict(**job, decision=row))
    write(args.run / 'summary.json', dict(planned=len(expected), completed=len(results),
          missing=sorted(set(expected)-set(results)), verdict_counts=counts,
          caveat='Predicted support is not Gold truth. Inspect review_queue; no QA or chain-coverage claim.'))
    write(args.run / 'review_queue.json', review)
    print(f'Completed {len(results)}/{len(expected)}; review queue {len(review)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, default=BASE / 'runs/v1')
    sub = parser.add_subparsers(dest='command', required=True)
    prep = sub.add_parser('prepare')
    prep.add_argument('--qids', help='Comma-separated existing query IDs; default all Multi66')
    prep.add_argument('--top-k', type=int, default=60)
    summary = sub.add_parser('summarize')
    summary.add_argument('--decisions', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'prepare' and args.top_k < 1:
        parser.error('--top-k must be positive')
    (prepare if args.command == 'prepare' else summarize)(args)


if __name__ == '__main__':
    main()
