"""Recorded-response mechanism probe; no QA Gold, no model or network calls.

The probes use extraction descriptions as queries. They are NOT natural QA/ACC.
G1/G2 here test record binding only, not the planned full event-aware methods.
"""
from __future__ import annotations
import argparse
import asyncio
from collections import defaultdict, Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import sys
import time

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
sys.path.insert(0, str(ROOT / 'research/graph_replay'))
from runtime import load_runtime, functions, MemoryGraph
from local_stage1 import read, sha, write, jsonl, digest, canonical, TAPES


def edit_distance(a, b):
    previous = list(range(len(b)+1))
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            current.append(min(previous[j]+1, current[-1]+1, previous[j-1]+int(left != right)))
        previous = current
    return previous[-1]


async def build(packs, manifest, env):
    graph = MemoryGraph()
    for batch in manifest['document_batches']:
        entity = defaultdict(list); relation = defaultdict(list)
        for cid in batch['chunk_ids']:
            if cid not in packs:
                continue
            for r in packs[cid]['entities']:
                entity[r['entity_name']].append(r)
            for r in packs[cid]['relations']:
                relation[tuple(sorted((r['src_id'], r['tgt_id'])))].append(r)
        for key, rows in entity.items():
            await env['_merge_nodes_then_upsert'](key, rows, graph, {})
        for (a, b), rows in relation.items():
            await env['_merge_edges_then_upsert'](a, b, rows, graph, {})
    return graph


def run(seed, out_name):
    assert os.environ.get('PYTHONHASHSEED') == str(seed), 'Launch with the documented PYTHONHASHSEED'
    if not out_name.replace('_', '').isalnum():
        raise ValueError('Unsafe output name')
    out = BASE / out_name
    out.mkdir(exist_ok=False)
    started = time.perf_counter()
    state = dict(pid=os.getpid(), status='running', phase='native_merge', seed=seed, network_calls=0)
    write(out / 'monitor_state.json', state)
    socket.create_connection = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('Network disabled'))
    socket.socket.connect = socket.create_connection
    packs = {p.stem: read(p) for p in sorted((TAPES / 'extractions').glob('*.json'))}
    manifest = read(TAPES / 'manifest.json')
    env = load_runtime(TAPES / 'source')
    env['edit_distance'] = edit_distance
    functions((TAPES / 'source/utils.py.txt').read_text(encoding='utf-8'), ['calculate_similarity'], env, 'frozen/utils.py')
    # Every await here calls only immediate MemoryGraph coroutines. Drive that
    # coroutine directly: Windows asyncio creates a local socket pair even for
    # these purely in-memory operations, which the strict offline guard blocks.
    coroutine = build(packs, manifest, env)
    try:
        unexpected = coroutine.send(None)
    except StopIteration as finished:
        graph = finished.value
    else:
        coroutine.close()
        raise RuntimeError(f'Unexpected asynchronous I/O in offline merge: {unexpected!r}')
    node_records = defaultdict(list); edge_records = defaultdict(list)
    for pack in packs.values():
        for row in pack['entities']:
            node_records[row['entity_name']].append(row)
        for row in pack['relations']:
            edge_records[tuple(sorted((row['src_id'], row['tgt_id'])))].append(row)
            # Native merge can create UNKNOWN nodes from relationship descriptions.
            for endpoint in set((row['src_id'], row['tgt_id'])):
                node_records[endpoint].append(row)
    probes = []; groups = []; positions = Counter()
    state['phase']='description_self_query_probes'; write(out / 'monitor_state.json', state)
    for kind, data, records in [('node', graph.nodes, node_records), ('edge', graph.edges, edge_records)]:
        for key, row in sorted(data.items(), key=lambda item: str(item[0])):
            sources = row['source_id'].split('<SEP>'); descs = row['description'].split('<SEP>')
            true = defaultdict(set)
            for r in records[key]:
                true[r['description']].add(r['source_id'])
            eligible = len(sources) == len(descs) and len(sources) > 5
            known = sum(bool(true[d]) for d in descs)
            matched = sum(s in true[d] for d,s in zip(descs,sources)) if eligible else None
            groups.append(dict(kind=kind, key=key, source_count=len(sources), description_count=len(descs),
                all_descriptions_have_recorded_witness=known==len(descs),
                native_position_filter_eligible=eligible, correct_positions=matched))
            if not eligible:
                continue
            positions[kind + '_eligible_groups'] += 1
            positions[kind + '_position_count'] += len(descs)
            positions[kind + '_correct_positions'] += matched
            for target in descs:
                if not true[target]:
                    continue
                k = int(max(5, len(sources)/2))
                selected_positions = env['calculate_similarity'](descs, target, k=k)
                flat = [sources[i] for i in selected_positions]
                # A strong late repair reads all the original records, including
                # those flattened aggregation cannot pair. Exactly the same k cap.
                ranked = sorted(records[key], key=lambda r: (
                    -float(1-edit_distance(target.lower().split(), r['description'].lower().split()) /
                           max(len(target.lower().split()),len(r['description'].split()))), r['record_id']))
                repaired = list(dict.fromkeys(r['source_id'] for r in ranked))[:k]
                # Early preservation uses the same original records and ordering.
                preserved = list(repaired)
                truth = true[target]
                probes.append(dict(kind=kind, key=key, description=target, true_source_ids=sorted(truth),
                    source_cap=k, G0_positional_sources=flat, G1_late_record_lookup=repaired,
                    G2_early_record_view=preserved, G0_retains_witness=bool(set(flat)&truth),
                    G1_retains_witness=bool(set(repaired)&truth), G2_retains_witness=bool(set(preserved)&truth)))
    assert all(p['G1_retains_witness'] and p['G2_retains_witness'] for p in probes)
    summary = dict(scope='241 independently re-extracted same-text chunks; not original-current-graph lineage',
        query_design='One extraction-description self-query per eligible native node/edge description; constructed probes, not QA questions',
        seed=seed, chunks=len(packs), native_nodes=len(graph.nodes), native_edges=len(graph.edges),
        positions=dict(positions), probes=len(probes),
        G0_retained=sum(p['G0_retains_witness'] for p in probes),
        G1_retained=sum(p['G1_retains_witness'] for p in probes),
        G2_retained=sum(p['G2_retains_witness'] for p in probes),
        G1_G2_identical=all(p['G1_late_record_lookup']==p['G2_early_record_view'] for p in probes),
        model_forward_passes=0, network_calls=0, new_acc=None,
        warning='Record-source retention, not semantic support, end-to-end recall or evidence-chain validity. Identical early/late views are a by-construction equivalence control, not novel method superiority.',
        input_tape_hash=digest(canonical([[cid,p['pack_sha256']] for cid,p in sorted(packs.items())])),
        script_sha256=sha(Path(__file__)), elapsed_seconds=time.perf_counter()-started)
    jsonl(out / 'probes.jsonl', probes)
    write(out / 'groups.json', groups)
    write(out / 'metrics.json', summary)
    write(out / 'native_graph.json', dict(nodes=graph.nodes,
        edges=[dict(src_id=a,tgt_id=b,**row) for (a,b),row in sorted(graph.edges.items())]))
    state.update(status='completed', phase='complete', elapsed_seconds=summary['elapsed_seconds'],
                 finished_at=datetime.now(timezone.utc).isoformat())
    write(out / 'monitor_state.json', state)
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--seed',type=int,required=True)
    parser.add_argument('--out-name', required=True)
    args = parser.parse_args()
    run(args.seed, args.out_name)
