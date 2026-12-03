"""Offline natural-edge deletion experiment; no API or original index writes."""
import asyncio
import copy
import csv
import gzip
import json
import hashlib
import os
import sys
from pathlib import Path

import run_audit as audit

OUT = Path(__file__).resolve().parent / 'h1_counterfactual'


def load_trace(path):
    with gzip.open(path, 'rt', encoding='utf-8') as handle:
        return json.load(handle)


def indexed_edge_vote(path_dict, edge_list):
    """Equivalent ordered directed-pair lookup, including duplicate pair votes."""
    result = copy.deepcopy(path_dict)
    lookup = {}
    for position, edge in enumerate(edge_list):
        pair = (edge['src_id'], edge['tgt_id'])
        lookup.setdefault(pair, []).append((position, pair))
    appended = {}
    for item in result.values():
        for path, scores in item['Path'].items():
            if scores:
                matches = sorted(entry for pair in set(zip(path, path[1:]))
                                 for entry in lookup.get(pair, []))
                pairs = [pair for _, pair in matches]
                if pairs:
                    appended.setdefault(path, []).extend(pairs)
                scores.append(len(pairs))
    return result, appended


async def main(start=0, stop=66):
    OUT.mkdir(exist_ok=True)
    tokenizer_cache = audit.ROOT / 'experiments/evidence_loss_ablation/cache/tiktoken'
    tokenizer_file = tokenizer_cache / hashlib.sha1(b'https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken').hexdigest()
    assert audit.file_sha(tokenizer_file) == '446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
    os.environ['TIKTOKEN_CACHE_DIR'] = str(tokenizer_cache)
    before = audit.fingerprint()
    graph = audit.gload()
    chunks = audit.read(audit.ROOT / 'LiHua-World-bge-m3/kv_store_text_chunks.json')
    questions = audit.read(audit.ROOT / 'dataset/LiHua-World/qa/query_set.json')
    with (audit.OUT / '03_natural_graph_errors.csv').open(encoding='utf-8-sig') as handle:
        edges = [r for r in csv.DictReader(handle) if r['category'] == 'C']
    assert len(edges) == 3
    arms = {r['audit_id']: [r] for r in edges}
    arms['all_three'] = edges
    env = audit.runtime()
    env['edge_vote_path'] = indexed_edge_vote
    original_split = env['split_string_by_multi_markers']
    split_cache = {}

    def split(content, markers):
        key = (content, tuple(markers))
        if key not in split_cache:
            split_cache[key] = original_split(content, markers)
        return list(split_cache[key])

    env['split_string_by_multi_markers'] = split
    original_path2chunk = env['path2chunk']
    path_cache = {}

    async def path2chunk(paths, graph_store, pairs, query, max_chunks=5):
        # Only edge existence changes; equal ordered paths/pairs read the same
        # immutable node and edge attributes in every deletion arm.
        key = json.dumps(([ (k, v['Score'], list(v['Path'].items())) for k, v in paths.items()],
                          list(pairs.items()), query, max_chunks), ensure_ascii=False)
        if key not in path_cache:
            path_cache[key] = copy.deepcopy(await original_path2chunk(paths, graph_store, pairs, query, max_chunks))
        return copy.deepcopy(path_cache[key])

    env['path2chunk'] = path2chunk
    original_similarity = env['calculate_similarity']
    cache = {}

    def similarity(sentences, target, method='levenshtein', n=1, k=1):
        key = (tuple(sentences), target, method, n, k)
        if key not in cache:
            cache[key] = original_similarity(sentences, target, method=method, n=n, k=k)
        return list(cache[key])

    env['calculate_similarity'] = similarity
    checkpoint = OUT / f'part_{start}_{stop}.json'
    records = audit.read(checkpoint) if checkpoint.exists() else []
    for query in audit.qpublic()[start:stop]:
        qid = query['id']
        if {r['arm'] for r in records if r['query_id'] == qid} == set(arms):
            print(f'Q{qid} checkpoint reused', flush=True)
            continue
        candidate = audit.read(audit.OUT / 'candidates' / f'{qid}.json')
        cache.clear()
        path_cache.clear()
        baseline_path = OUT / 'traces' / 'baseline' / f'{qid}.json.gz'
        clean = await audit.retrieve(candidate, graph, env, chunks, baseline_path)
        historical = load_trace(audit.OUT / 'traces/clean' / f'{qid}.json.gz')
        fields = ['scored_paths', 'pairs_append', 'last_paths', 'anchor_chunks', 'selected_chunk_ids', 'final_context']
        normalized = load_trace(baseline_path)
        assert all(normalized[k] == historical[k] for k in fields), f'Baseline mismatch Q{qid}'
        base_score = audit.score(questions[qid], clean, chunks)
        for arm, removed in arms.items():
            altered = copy.deepcopy(graph)
            for edge in removed:
                altered.remove_edge(edge['source_entity'], edge['target_entity'])
            # Removing edges preserves the relative order of every surviving neighbor.
            for node in graph:
                assert list(altered[node]) == [v for v in graph[node] if altered.has_edge(node, v)]
            trace = await audit.retrieve(candidate, altered, env, chunks, OUT / 'traces' / arm / f'{qid}.json.gz')
            scored = audit.score(questions[qid], trace, chunks)
            before_ids, after_ids = clean['selected_chunk_ids'], trace['selected_chunk_ids']
            records.append(dict(query_id=qid, arm=arm,
                removed_edges=[r['audit_id'] for r in removed], baseline=base_score, intervention=scored,
                recall_delta=scored['recall'] - base_score['recall'],
                paths_changed=clean['scored_paths'] != trace['scored_paths'],
                last_paths_changed=clean['last_paths'] != trace['last_paths'],
                context_changed=clean['final_context'] != trace['final_context'],
                selected_order_changed=before_ids != after_ids,
                selected_set_changed=set(before_ids) != set(after_ids),
                added_chunks=sorted(set(after_ids)-set(before_ids)),
                removed_chunks=sorted(set(before_ids)-set(after_ids))))
        audit.dump(OUT / f'part_{start}_{stop}.json', records)
        print(f'Q{qid} completed: baseline verified + 4 deletions', flush=True)
    after = audit.fingerprint()
    assert before == after, 'Original inputs changed during experiment'
    audit.dump(OUT / f'verification_{start}_{stop}.json', dict(inputs_unchanged=True,
        baseline_exact_match=True, similarity_cache='exact input memoization; fresh-list return',
        split_cache='exact content and marker tuple; fresh-list return',
        path_cache='equal ordered paths, scores, pairs, query and budget; node/edge attributes immutable',
        edge_vote='ordered directed-pair index; baseline and native pilot parity verified',
        input_hashes=before, script_sha256=audit.file_sha(__file__), records=len(records)))


if __name__ == '__main__':
    asyncio.run(main(*map(int, sys.argv[1:])))
