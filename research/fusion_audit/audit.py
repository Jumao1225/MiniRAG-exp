"""Offline audit of MiniRAG fusion; no model/network calls or index mutations.

Executes AST-extracted repository functions with in-memory storage doubles.
Controlled probes isolate mechanisms, not end-to-end RAG performance.
"""
import ast
import argparse
import asyncio
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SEP = "<SEP>"


def split(text, markers):
    return [s.strip() for s in re.split("|".join(re.escape(m) for m in markers), text) if s.strip()]


def edit_distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def extract_functions(path, names, namespace):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    assert {n.name for n in functions} == set(names)
    for n in functions:
        n.returns = None
        for a in n.args.args:
            a.annotation = None
    exec(compile(ast.fix_missing_locations(ast.Module(body=functions, type_ignores=[])), str(path), "exec"), namespace)


class Store:
    def __init__(self, nodes=None, edges=None):
        self.nodes = nodes or {}
        self.edges = edges or {}

    async def get_node(self, key):
        return self.nodes.get(key)

    async def has_node(self, key):
        return key in self.nodes

    async def upsert_node(self, key, node_data):
        self.nodes[key] = node_data

    async def has_edge(self, a, b):
        return (a, b) in self.edges or (b, a) in self.edges

    async def get_edge(self, a, b):
        return self.edges.get((a, b), self.edges.get((b, a)))

    async def upsert_edge(self, a, b, edge_data):
        self.edges[a, b] = edge_data


def node(source, description="neutral"):
    return {"entity_type": "PERSON", "source_id": source, "description": description}


def graph_snapshot():
    snapshot = OUT / "snapshot"
    snapshot.mkdir(exist_ok=True)
    names = ["graph_chunk_entity_relation.graphml", "kv_store_text_chunks.json", "kv_store_full_docs.json"]
    hashes = {}
    for name in names:
        target = snapshot / name
        if not target.exists():
            shutil.copyfile(ROOT / "LiHua-World-bge-m3" / name, target)
        hashes[name] = hashlib.sha256(target.read_bytes()).hexdigest()
    ns = {"g": "http://graphml.graphdrawing.org/xmlns"}
    tree = ET.parse(snapshot / names[0]).getroot()
    keys = {e.attrib["id"]: e.attrib["attr.name"] for e in tree.findall("g:key", ns)}
    attrs = lambda e: {keys[d.attrib["key"]]: d.text or "" for d in e}
    nodes = {e.attrib["id"]: attrs(e) for e in tree.findall(".//g:node", ns)}
    edges = {(e.attrib["source"], e.attrib["target"]): attrs(e) for e in tree.findall(".//g:edge", ns)}
    chunks = json.loads((snapshot / names[1]).read_text(encoding="utf-8"))
    docs = json.loads((snapshot / names[2]).read_text(encoding="utf-8"))
    def dates(row):
        result = set()
        for cid in split(row.get("source_id", ""), [SEP]):
            text = chunks.get(cid, {}).get("content", "")
            result.update(re.findall(r"Time:\s*(\d{8}_\d{2}:\d{2})", text))
        return sorted(result)
    def counts(rows):
        values = list(rows.values())
        multi = [v for v in values if len(split(v.get("source_id", ""), [SEP])) > 1]
        return {"total": len(values), "multi_source": len(multi),
                "description_source_count_mismatch": sum(len(split(v.get("description", ""), [SEP])) != len(split(v.get("source_id", ""), [SEP])) for v in values),
                "equal_count_over_five": sum(len(split(v.get("description", ""), [SEP])) == len(split(v.get("source_id", ""), [SEP])) > 5 for v in values),
                "multiple_chat_timestamps": sum(len(dates(v)) > 1 for v in values),
                "missing_source_references": sum(cid not in chunks for v in values for cid in split(v.get("source_id", ""), [SEP]))}
    examples = []
    for key in ['"BREAD DELIVERY"', '"ALICE"', '"LIHUA"', '"WOLFGANGSCHULZ"']:
        if key in nodes:
            v = nodes[key]
            examples.append({"entity": key, "descriptions": split(v["description"], [SEP]), "source_ids": split(v["source_id"], [SEP]), "timestamps": dates(v)})
    coverage = []
    qa = json.loads((ROOT / "dataset/LiHua-World/qa/query_set.json").read_text(encoding="utf-8"))
    stamps = set(t for v in chunks.values() for t in re.findall(r"Time:\s*(\d{8}_\d{2}:\d{2})", v['content']))
    for key, q in qa.items():
        if q['type'] == 'Null':
            continue
        refs = [e.strip().removeprefix('Time: ') for e in q['evidence'].split('<and>')]
        refs = [re.sub(r'_(\d{2})(\d{2})$', r'_\1:\2', e) for e in refs]
        if all(e in stamps for e in refs):
            coverage.append({"id": key, **q})
    return nodes, edges, chunks, {"hashes": hashes, "documents": len(docs), "chunks": len(chunks),
            "nodes": counts(nodes), "edges": counts(edges), "examples": examples,
            "fully_covered_answerable_queries": len(coverage), "covered_query_types": dict(collections.Counter(q['type'] for q in coverage)),
            "covered_queries": coverage}


async def probes(env):
    result = {}
    # Equal list lengths cannot establish correspondence. Use actual merged order,
    # then find a selected-description slot whose source has a different description.
    descriptions = {f"chunk-{i}": f"event{i} location{i} detail{i}" for i in range(12)}
    s = Store()
    await env['_merge_nodes_then_upsert']('TARGET', [node(cid, desc) for cid, desc in descriptions.items()], s, {})
    merged = s.nodes['TARGET']
    ds = split(merged['description'], [SEP]); ids = split(merged['source_id'], [SEP])
    cases = []
    for desc in ds:
        chosen = env['calculate_similarity'](ds, desc, k=6)
        wrong = [ids[i] for i in chosen if descriptions[ids[i]] != ds[i]]
        expected_id = next(k for k, v in descriptions.items() if v == desc)
        selected = [ids[i] for i in chosen]
        cases.append({"query": desc, "selected_sources": selected, "true_source": expected_id,
                      "wrong_description_source_pairs": len(wrong), "true_source_retained": expected_id in selected})
    bad = next((c for c in cases if not c['true_source_retained']), cases[0])
    s.nodes['SEED'] = node('seed-source')
    paths = {'SEED': {'Score': 1, 'Path': {('SEED', 'TARGET'): [0, 0]}}}
    actual = await env['path2chunk'](paths, s, {}, bad['query'], max_chunks=20)
    result['independent_provenance_lists'] = {"merged_description_order": ds, "merged_source_order": ids,
        "positional_mismatch_count": sum(descriptions[cid] != desc for cid, desc in zip(ids, ds)),
        "queries_losing_true_source": sum(not c['true_source_retained'] for c in cases),
        "total_controlled_queries": len(cases), "example": bad, "actual_path2chunk_sources": actual['SEED']['Path']}
    paired_sources = [next(cid for cid, original in descriptions.items() if original == desc) for desc in ds]
    paired_retained = []
    for desc in ds:
        indices = env['calculate_similarity'](ds, desc, k=6)
        true_id = next(cid for cid, original in descriptions.items() if original == desc)
        paired_retained.append(true_id in [paired_sources[i] for i in indices])
    result['independent_provenance_lists']['paired_record_control_retained'] = sum(paired_retained)
    assert all(paired_retained)
    # Only first edge's evidence is included; endpoints here have disjoint sources.
    s = Store({'A': node('node-a', 'alpha'), 'B': node('node-b', 'beta'), 'C': node('node-c', 'gamma')},
              {('A', 'B'): {'source_id': 'edge-ab'}, ('B', 'C'): {'source_id': 'edge-bc'}})
    p = ('A', 'B', 'C')
    out = await env['path2chunk']({'A': {'Score': 1, 'Path': {p: [0, 2]}}}, s, {p: [('A', 'B'), ('B', 'C')]}, 'query', 20)
    result['first_edge_only'] = {"expected_edge_sources": ['edge-ab', 'edge-bc'], "selected": out['A']['Path'], "second_edge_missing": 'edge-bc' not in out['A']['Path']}
    # A high-scoring earlier path disappears because last count_dict is used.
    s = Store({'A': node('seed', 'alpha'), 'B': node('gold-evidence', 'beta'), 'C': node('distractor', 'gamma')})
    out = await env['path2chunk']({'A': {'Score': 1, 'Path': {('A', 'B'): [9, 9], ('A', 'C'): [0, 0]}}}, s, {}, 'query', 3)
    result['last_path_only'] = {"earlier_path_score_components": [9, 9], "last_path_score_components": [0, 0], "selected": out['A']['Path'], "earlier_evidence_missing": 'gold-evidence' not in out['A']['Path']}
    s = Store({'A': node('seed', 'alpha'), 'B': node('evidence-b', 'same description'), 'C': node('evidence-c', 'same description')})
    out = await env['path2chunk']({'A': {'Score': 1, 'Path': {('A', 'B', 'C'): [0, 0]}}}, s, {}, 'query', 20)
    result['description_cache_collision'] = {"selected": out['A']['Path'], "second_entity_source_missing": 'evidence-c' not in out['A']['Path'], "cause": "Distinct nodes use the first description string as cache key."}
    # In-memory repairs distinguish implementation defects from representation loss.
    source = (ROOT / 'minirag/operate.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    f = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'path2chunk')
    repaired = ast.get_source_segment(source, f)
    repaired = repaired.replace('''                text_units = [
                    split_string_by_multi_markers(dp["source_id"], [GRAPH_FIELD_SEP])
                    for dp in edge_datas  # chunk ID
                ][0]''', '''                text_units = [cid for dp in edge_datas for cid in split_string_by_multi_markers(dp["source_id"], [GRAPH_FIELD_SEP])]''')
    repaired = repaired.replace('''            if query is not None:
                for dp in node_datas:''', '''            if query is not None:
                for ents, dp in zip(pathtuple[1:], node_datas):''')
    repaired = repaired.replace('descriptionlist_node[0]', 'str(ents)')
    repaired = repaired.replace('''        else:
            for id in count_dict.most_common(max_chunks):''', '''        else:
            for id in node_chunk_id.most_common(max_chunks):''')
    repaired_env = dict(env)
    exec(repaired, repaired_env)
    fixed = repaired_env['path2chunk']
    s = Store({'A': node('node-a', 'alpha'), 'B': node('node-b', 'beta'), 'C': node('node-c', 'gamma')}, {('A', 'B'): {'source_id': 'edge-ab'}, ('B', 'C'): {'source_id': 'edge-bc'}})
    edge_out = await fixed({'A': {'Score': 1, 'Path': {('A', 'B', 'C'): [0, 2]}}}, s, {('A', 'B', 'C'): [('A', 'B'), ('B', 'C')]}, 'query', 20)
    s = Store({'A': node('seed', 'alpha'), 'B': node('gold-evidence', 'beta'), 'C': node('distractor', 'gamma')})
    path_out = await fixed({'A': {'Score': 1, 'Path': {('A', 'B'): [9, 9], ('A', 'C'): [0, 0]}}}, s, {}, 'query', 3)
    s = Store({'A': node('seed', 'alpha'), 'B': node('evidence-b', 'same description'), 'C': node('evidence-c', 'same description')})
    cache_out = await fixed({'A': {'Score': 1, 'Path': {('A', 'B', 'C'): [0, 0]}}}, s, {}, 'query', 20)
    result['in_memory_implementation_repairs'] = {'all_edge_sources': edge_out['A']['Path'], 'all_path_sources': path_out['A']['Path'], 'entity_key_cache_sources': cache_out['A']['Path'], 'production_code_modified': False}
    assert 'edge-bc' in edge_out['A']['Path']
    assert 'gold-evidence' in path_out['A']['Path']
    assert 'evidence-c' in cache_out['A']['Path']
    # Construct factual records showing relation/time/provenance binding loss.
    records = [{"description": "Alice invited Bob on January 1", "source_id": "january", "keywords": "invitation", "weight": 1},
               {"description": "Bob paid Alice on February 1", "source_id": "february", "keywords": "payment", "weight": 1}]
    s = Store({'ALICE': node('january'), 'BOB': node('february')})
    await env['_merge_edges_then_upsert']('ALICE', 'BOB', records, s, {})
    result['relation_fusion'] = {"input_records": records, "merged_edge": s.edges['ALICE', 'BOB'],
        "note": "Descriptions still contain dates/directions as text; structured record binding is absent."}
    return result


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--result-name', default='audit_results.json')
    args = parser.parse_args()
    if Path(args.result_name).name != args.result_name:
        raise ValueError('result-name must be a filename')
    OUT.mkdir(exist_ok=True)
    env = {'asyncio': asyncio, 'Counter': collections.Counter, 'GRAPH_FIELD_SEP': SEP,
           'split_string_by_multi_markers': split, 'edit_distance': edit_distance}
    extract_functions(ROOT / 'minirag/utils.py', ['calculate_similarity'], env)
    extract_functions(ROOT / 'minirag/operate.py', ['_merge_nodes_then_upsert', '_merge_edges_then_upsert', 'path2chunk', 'kwd2chunk'], env)
    nodes, edges, chunks, stats = graph_snapshot()
    # Real graph probe: isolate a single existing seed without vector retrieval.
    real = []
    store = Store(nodes, edges)
    for case in stats['covered_queries']:
        if not re.search(r'alice|bread|bakery', case['question'], re.I):
            continue
        for seed in ['"ALICE"', '"BREAD DELIVERY"']:
            if seed not in nodes:
                continue
            out = await env['path2chunk']({seed: {'Score': 1, 'Path': {}}}, store, {}, case['question'], 3)
            selected = out[seed]['Path']
            timestamps = [re.findall(r'Time:\s*(\d{8}_\d{2}:\d{2})', chunks[cid]['content']) for cid in selected]
            gold = [e.strip() for e in case['evidence'].split('<and>')]
            retained = set(t for ts in timestamps for t in ts) & set(gold)
            real.append({'query_id': case['id'], 'question': case['question'], 'gold_timestamps': gold,
                         'fixed_seed': seed, 'selected_sources': selected, 'selected_timestamps': timestamps,
                         'gold_recall': len(retained) / len(gold), 'all_gold_retained': set(gold) <= retained,
                         'scope': 'isolated zero-path fallback, not full query pipeline'})
    payload = {"scope": "Local implementation, partial frozen index, controlled AST probes; no end-to-end model evaluation",
               "python_hash_seed": os.environ.get('PYTHONHASHSEED', 'random'),
               "code_sha256": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in ['minirag/operate.py', 'minirag/utils.py', 'minirag/kg/networkx_impl.py']},
               "snapshot_audit": stats, "controlled_probes": await probes(env), "real_graph_fallback_probes": real}
    mu = json.loads((ROOT / 'dataset/MultiHop-RAG/raw/MultiHopRAG.json').read_text(encoding='utf-8'))
    li = json.loads((ROOT / 'dataset/LiHua-World/qa/query_set.json').read_text(encoding='utf-8'))
    answerable = [q for q in mu if q['evidence_list']]
    payload['dataset_context'] = {
        'LiHua': {'types': dict(collections.Counter(q['type'] for q in li.values())),
                  'multi_before_or_after_queries': sum(bool(re.search(r'\b(before|after)\b', q['question'].lower())) for q in li.values() if q['type'] == 'Multi')},
        'MultiHop': {'types': dict(collections.Counter(q['question_type'] for q in mu)),
                     'answerable_queries': len(answerable),
                     'distinct_evidence_documents': dict(collections.Counter(len(set(e['url'] for e in q['evidence_list'])) for q in answerable)),
                     'multiple_sources': sum(len(set(e['source'] for e in q['evidence_list'])) > 1 for q in answerable),
                     'metadata_keyword_queries': sum(bool(re.search(r'article|report|according to|published', q['query'], re.I)) for q in answerable)},
        'keyword_measure_note': 'Metadata keywords are descriptive cues, not manual classification of causal dependence.'}
    (OUT / args.result_name).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({"snapshot": {k: v for k, v in stats.items() if k not in ['examples', 'covered_queries', 'hashes']},
                      "controlled_probes": payload['controlled_probes'], "real_graph_fallback_probes": real}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    asyncio.run(main())
