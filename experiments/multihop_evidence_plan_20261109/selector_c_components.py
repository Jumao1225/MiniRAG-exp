"""Separate the two interventions combined in the C arm."""
from collections import defaultdict

from evaluate import fact_covered, read, sha, write
from selector_ablation import OUT, inputs, pack, round_robin, tokens


def main():
    evaluations, traces, chunks, bodies = inputs()
    baseline_path = OUT / 'diagnostics/per_query.json'
    baseline = {r['qid']: r['fact_hits'] for r in read(baseline_path) if r['arm'] == 'A'}
    pilot = set(read(OUT / 'diagnostics/pilot_contexts.json'))
    counts = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    rows = []
    for ev in evaluations:
        qid = str(ev['qid'])
        evidence = ev['evidence']
        if not evidence:
            continue
        ranking = traces[qid]['stages']['reranked100']
        for arm, order, dedup in (
                ('dedup_only', ranking, True),
                ('round_robin_only', round_robin(ranking, chunks), False)):
            selected, trials, context, spans = pack(order, chunks, bodies, 6000, dedup)
            assert tokens(context) <= 6000
            hits = [fact_covered(fact, spans, bodies) for fact in evidence]
            regained = sum(new and not old for old, new in zip(baseline[qid], hits))
            displaced = sum(old and not new for old, new in zip(baseline[qid], hits))
            rows.append(dict(qid=qid, arm=arm, selected=selected, hits=hits,
                             regained=regained, displaced=displaced))
            for cohort in (('development', 'reviewed9') if qid in pilot else ('development',)):
                metrics = counts[cohort][arm]
                metrics['questions'] += 1
                metrics['complete'] += all(hits)
                metrics['facts'] += len(hits)
                metrics['hits'] += sum(hits)
                metrics['regained'] += regained
                metrics['displaced'] += displaced
    write(OUT / 'c_components.json', dict(counts=counts, rows=rows,
          baseline_sha256=sha(baseline_path), replay_source_sha256=sha(OUT.parents[2]/'selector_ablation.py')))
    print(dict(counts))


if __name__ == '__main__':
    main()
