"""Replay sealed development rankings without retrieval or model calls."""
import argparse
from collections import defaultdict
import csv
import re

import regex
import tiktoken

from evaluate import BASE, fact_covered, read, sha, write

RUN = BASE / 'runs/v1'
OUT = RUN / 'selector_ablation'
ENC = tiktoken.get_encoding('o200k_base')
TOKEN_PIECE = regex.compile(ENC._pat_str)
SEPARATOR = '\n\n'
ARMS = {'A': 6000, 'B9000': 9000, 'B12000': 12000, 'C': 6000, 'D': 6000}


def tokens(text):
    return len(ENC.encode(text, disallowed_special=()))


def round_robin(pool, chunks):
    queues = defaultdict(list)
    for cid in pool:
        queues[chunks[cid]['doc_id']].append(cid)
    return [queue[index] for index in range(max(map(len, queues.values()), default=0))
            for queue in queues.values() if index < len(queue)]


def uncovered(start, end, existing):
    pieces = []
    for left, right in sorted(existing):
        if right <= start or left >= end:
            continue
        if left > start:
            pieces.append((start, left))
        start = max(start, right)
    if start < end:
        pieces.append((start, end))
    return pieces


def pack(order, chunks, bodies, budget, dedup=False, proxy=None):
    selected, trials, blocks = [], {}, []
    spans = defaultdict(list)
    remaining = list(order)
    covered = set()
    prefix_tokens = 0
    tail = ''
    while remaining:
        cid = remaining[0]
        if proxy is not None:
            cid = max(remaining, key=lambda item: len(proxy[item] - covered))
        remaining.remove(cid)
        chunk = chunks[cid]
        did = chunk['doc_id']
        pieces = [(chunk['start'], chunk['end'])]
        if dedup:
            pieces = uncovered(*pieces[0], spans[did])
        if not pieces:
            trials[cid] = dict(reason='overlap_only', attempted_tokens=None, spans=[])
            continue
        header = chunk['text'][:-len(chunk['body'])]
        block = f'[Source {cid}]\n' + header + '\n[…source gap…]\n'.join(
            bodies[did][left:right] for left, right in pieces)
        prefixed = SEPARATOR + block if blocks else block
        # The separator can merge with punctuation/whitespace at the previous end.
        # Its leading newlines and the source header delimit all preceding regex pieces.
        count = prefix_tokens + tokens(tail + prefixed)
        accepted = count <= budget
        gain = proxy[cid] - covered if proxy is not None else set()
        trials[cid] = dict(reason=('condition_proxy_gain' if gain else 'selected')
                                  if accepted else 'would_exceed_budget',
                           attempted_tokens=count, spans=pieces, proxy_gain=sorted(gain))
        if accepted:
            selected.append(cid)
            blocks.append(block)
            tail = list(TOKEN_PIECE.finditer(block))[-1].group()
            prefix_tokens = count - tokens(tail)
            spans[did].extend(pieces)
            covered.update(gain)
    return selected, trials, '\n\n'.join(blocks), spans


def inputs():
    """Verify the replay dependencies against the original retrieval seal."""
    seal = read(RUN / 'retrieval_seal.json')
    manifest_path = RUN / 'retrieval_manifest.json'
    assert sha(manifest_path) == seal['manifest_sha256']
    manifest = read(manifest_path)
    assert sha(RUN / 'chunks.json') == manifest['chunks_sha256']
    root = BASE.parents[1]
    for name, digest in manifest['source_hashes'].items():
        assert sha(root / name) == digest
    queries_path = RUN / 'data/dev_queries.json'
    assert sha(queries_path) == seal['queries_sha256']
    split = read(RUN / 'data/split_manifest.json')
    queries = read(queries_path)
    assert {str(q['qid']) for q in queries} == set(map(str, split['dev_ids']))
    assert not set(map(str, split['dev_ids'])) & set(map(str, split['test_ids']))
    traces = {}
    for query in queries:
        qid = str(query['qid'])
        path = RUN / 'traces' / (qid + '.json')
        assert sha(path) == seal['trace_hashes'][qid]
        trace = read(path)
        assert trace['question'] == query['question']
        assert len(trace['stages']['reranked100']) == 100
        traces[qid] = trace
    chunks = {c['id']: c for c in read(RUN / 'chunks.json')}
    bodies_by_url = {d['url']: d['body'] for d in read(root / 'dataset/MultiHop-RAG/raw/corpus.json')}
    bodies = {d['id']: bodies_by_url[d['url']] for d in read(root / 'dataset/MultiHop-RAG/document_manifest.json')}
    assert all(bodies[c['doc_id']][c['start']:c['end']] == c['body'] for c in chunks.values())
    evaluations = read(RUN / 'data/dev_evaluation.json')
    assert {str(r['qid']) for r in evaluations} == set(traces)
    return evaluations, traces, chunks, bodies


def main(stage):
    evaluations, traces, chunks, bodies = inputs()
    review_path = RUN / 'e2_matched_v2/semantic_review_summary.json'
    review = read(review_path)
    pilot = set(review['pass_ids'])
    conditions_path = BASE / 'selector_conditions.json'
    conditions = read(conditions_path) if stage == 'coverage' else {}
    if stage == 'coverage':
        from selector_proxy import map_candidates
        assert set(conditions) == pilot
    arm_names = ['D'] if stage == 'coverage' else ['A', 'B9000', 'B12000', 'C']
    counts = defaultdict(lambda: defaultdict(dict))
    facts, candidates, pilots, dev = [], [], {}, []
    for position, ev in enumerate(evaluations, 1):
        if position % 50 == 0 and stage == 'diagnostics':
            print(f'Replaying {position}/{len(evaluations)}', flush=True)
        qid = str(ev['qid'])
        trace = traces[qid]
        pool = trace['stages']['reranked100']
        if stage == 'coverage' and qid not in pilot:
            continue
        evidence = ev['evidence']
        original = trace['stages']['selected']
        baseline_spans = defaultdict(list)
        for cid in original:
            c = chunks[cid]
            baseline_spans[c['doc_id']].append((c['start'], c['end']))
        before = [fact_covered(f, baseline_spans, bodies) for f in evidence]
        matches = map_candidates(conditions[qid], pool, chunks) if stage == 'coverage' else {}
        proxy = {cid: set(items) for cid, items in matches.items()} if matches else None
        for arm in arm_names:
            order = round_robin(pool, chunks) if arm == 'C' else pool
            ids, trials, context, spans = pack(order, chunks, bodies, ARMS[arm], arm == 'C', proxy)
            length = tokens(context)
            if ids:
                assert length == trials[ids[-1]]['attempted_tokens']
            assert length <= ARMS[arm] and set(ids) <= set(pool)
            if arm == 'A':
                assert ids == original and context == trace['context']
                assert [trials[r['id']]['attempted_tokens'] for r in trace['packing_trials']] == [
                    r['tokens_if_added'] for r in trace['packing_trials']]
            hits = [fact_covered(f, spans, bodies) for f in evidence]
            regained = sum(not a and b for a, b in zip(before, hits))
            displaced = sum(a and not b for a, b in zip(before, hits))
            dev.append(dict(qid=qid, arm=arm, fact_hits=hits, regained=regained, displaced=displaced,
                            context_tokens=length, selected=ids))
            for cohort in (['development', 'reviewed9'] if qid in pilot else ['development']):
                totals = counts[cohort][arm] if stage != 'coverage' or cohort == 'reviewed9' else None
                if totals is not None and evidence:
                    counts[cohort][arm] = dict(
                        questions=totals.get('questions', 0) + 1,
                        complete=totals.get('complete', 0) + int(all(hits)),
                        facts=totals.get('facts', 0) + len(hits),
                        hits=totals.get('hits', 0) + sum(hits),
                        regained=totals.get('regained', 0) + regained,
                        displaced=totals.get('displaced', 0) + displaced)
            by_doc = defaultdict(list)
            for rank, cid in enumerate(pool, 1):
                c = chunks[cid]
                trial = trials[cid]
                record = dict(qid=qid, arm=arm, cid=cid, rank=rank,
                              score=trace['scores'][cid].get('rerank'),
                              block_tokens=tokens(f"[Source {cid}]\n" + c['text']),
                              selected=cid in ids, **trial)
                candidates.append(record)
                by_doc[c['doc_id']].append((c, record))
            for index, (fact, hit) in enumerate(zip(evidence, hits)):
                related = [r for c, r in by_doc[fact['doc_id']]
                           if any(c['start'] < end and start < c['end'] for start, end in fact['spans'])]
                facts.append(dict(qid=qid, arm=arm, fact_index=index, fact=fact['fact'],
                                  covered=hit, candidates=related))
            if qid in pilot:
                pilots.setdefault(qid, dict(question=trace['question'], arms={}))['arms'][arm] = dict(
                    selected=ids, context=context, context_tokens=length, hits=hits,
                    proxy_matches={cid: items for cid, items in matches.items() if items})
    directory = OUT / stage
    write(directory / 'summary.json', dict(counts=counts, trace_seal=sha(RUN/'retrieval_seal.json'),
        review_sha256=sha(review_path), selector_sha256=sha(__file__),
        conditions_sha256=sha(conditions_path) if conditions else None))
    write(directory / 'fact_lineage.json', facts)
    write(directory / 'per_query.json', dev)
    write(directory / 'pilot_contexts.json', pilots)
    with (directory / 'candidate_trials.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(dict.fromkeys(k for row in candidates for k in row)))
        writer.writeheader()
        writer.writerows(candidates)
    print(dict(counts))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['diagnostics', 'coverage'])
    main(parser.parse_args().stage)
