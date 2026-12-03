"""Read-only LiHua corpus/index/QA audit. No MiniRAG imports or model calls.

Writes only this experiment directory. Timestamp mapping reuses the existing
offline evidence helper. A timestamp is an annotation unit, not a gold graph path.
"""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import csv
import hashlib
import json
import re
import sys

import networkx as nx

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from research.graph_replay.evidence import _chunk_index, load_queries, normalize_timestamp
from reproduce.evaluate_results import score


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def distribution(values):
    return dict(sorted(Counter(values).items(), key=lambda kv: str(kv[0])))


def main():
    qa = ROOT / "dataset/LiHua-World/qa"
    storage = ROOT / "LiHua-World-bge-m3"
    query_path = qa / "query_set.json"
    chunks_path = storage / "kv_store_text_chunks.json"
    docs_path = storage / "kv_store_full_docs.json"
    graph_path = storage / "graph_chunk_entity_relation.graphml"
    raw_queries = read(query_path)
    queries = load_queries(raw_queries)
    chunks, docs = read(chunks_path), read(docs_path)
    graph = nx.read_graphml(graph_path)
    by_doc, _, time_chunks = _chunk_index(chunks)
    raw_paths = sorted((ROOT / "dataset/LiHua-World/data/LiHua-World").rglob("*.txt"))
    raw_manifest = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in raw_paths}
    doc_raw_paths = defaultdict(list)
    raw_contents = {}
    raw_times = defaultdict(list)
    for path in raw_paths:
        # Exactly the clean_text/compute_mdhash_id rule in utils.py:55,66;
        # avoid importing MiniRAG, which would initialize unrelated model code.
        content = path.read_text(encoding="utf-8").strip().replace("\x00", "")
        doc_id = "doc-" + hashlib.md5(content.encode()).hexdigest()
        doc_raw_paths[doc_id].append(path.relative_to(ROOT).as_posix())
        raw_contents[doc_id] = content
        for stamp in re.findall(r"^\s*Time:\s*([^\r\n]+)", content, re.M | re.I):
            raw_times[normalize_timestamp(stamp)].append(doc_id)
    components = sorted(nx.connected_components(graph), key=len, reverse=True)
    component_of = {node: index for index, nodes in enumerate(components) for node in nodes}
    chunk_entities = defaultdict(set)
    dangling_node_sources, dangling_edge_sources = [], []
    for node, attrs in graph.nodes(data=True):
        for cid in attrs.get("source_id", "").split("<SEP>"):
            if cid in chunks:
                chunk_entities[cid].add(node)
            elif cid:
                dangling_node_sources.append([node, cid])
    for u, v, attrs in graph.edges(data=True):
        for cid in attrs.get("source_id", "").split("<SEP>"):
            if cid and cid not in chunks:
                dangling_edge_sources.append([u, v, cid])
    timestamp_entities = {stamp: set().union(*(chunk_entities[cid] for cid in cids))
                          for stamp, cids in time_chunks.items()}
    distances = {}
    def min_distance(first, second):
        if first not in distances:
            # Exact multi-source shortest distances in the observed undirected graph.
            sources = timestamp_entities.get(first, set())
            distances[first] = nx.multi_source_dijkstra_path_length(graph, sources, weight=None) if sources else {}
        target_nodes = timestamp_entities.get(second, set())
        possible = [distances[first][node] for node in target_nodes if node in distances[first]]
        return min(possible) if possible else None

    mapping, anomalies = {}, []
    for q in queries:
        values = str(q.get("evidence", "")).split("<and>")
        evidence = []
        null = str(q["type"]).lower() == "null"
        for value in values:
            stamp = normalize_timestamp(value)
            cids = sorted(time_chunks.get(stamp, ())) if stamp else []
            dids = sorted({chunks[cid]["full_doc_id"] for cid in cids})
            paths = sorted({p for did in dids for p in doc_raw_paths.get(did, ())})
            evidence.append({"raw_evidence": value, "timestamp": stamp,
                             "chunk_ids": cids, "doc_ids": dids, "raw_paths": paths,
                             "entity_node_ids": sorted(timestamp_entities.get(stamp, ())),
                             "status": "not_applicable_null" if null else
                                       "mapped" if cids and paths else "unresolved"})
        all_cids = sorted({cid for ev in evidence for cid in ev["chunk_ids"]})
        all_dids = sorted({did for ev in evidence for did in ev["doc_ids"]})
        pairs = []
        if q["type"] == "Multi":
            for left, right in combinations(evidence, 2):
                le = set(left["entity_node_ids"])
                re_ = set(right["entity_node_ids"])
                pairs.append({"timestamps": [left["timestamp"], right["timestamp"]],
                              "shared_entities": sorted(le & re_),
                              "minimum_entity_edge_distance": min_distance(left["timestamp"], right["timestamp"]),
                              "connected": bool({component_of[n] for n in le} & {component_of[n] for n in re_})})
        entry = {"id": q["id"], "type": q["type"], "question": q["question"],
                 "gold_answer": q.get("answer"), "raw_evidence": q.get("evidence"),
                 "evidence_units": evidence, "chunk_ids": all_cids, "doc_ids": all_dids,
                 "raw_paths": sorted({p for ev in evidence for p in ev["raw_paths"]}),
                 "all_evidence_resolved": all(ev["status"] == "mapped" for ev in evidence),
                 "support_entity_connectivity": pairs}
        mapping[q["id"]] = entry
        if not null and not entry["all_evidence_resolved"]:
            anomalies.append({"id": q["id"], "issue": "unresolved_evidence", "evidence": q.get("evidence")})
        if "\t" in str(q.get("answer", "")):
            anomalies.append({"id": q["id"], "issue": "tab_in_answer_review_required", "answer": q.get("answer")})
        if not null and len(values) != len(set(values)):
            anomalies.append({"id": q["id"], "issue": "duplicate_evidence_timestamp", "evidence": q.get("evidence")})
        if any(len(ev["doc_ids"]) > 1 for ev in evidence):
            anomalies.append({"id": q["id"], "issue": "timestamp_maps_multiple_documents"})
    duplicates = defaultdict(list)
    for q in queries:
        duplicates[q["question"]].append(q["id"])
    duplicates = {text: ids for text, ids in duplicates.items() if len(ids) > 1}
    for text, ids in duplicates.items():
        anomalies.append({"issue": "duplicate_question", "ids": ids, "question": text,
                          "answers": [mapping[i]["gold_answer"] for i in ids]})
    with (qa / "query_set.csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    prepared = read(qa / "prepared_queries.json")
    csv_mismatches = []
    for index, (q, row) in enumerate(zip(queries, csv_rows)):
        for key, csv_key in [("question", "Question"), ("answer", "Gold Answer"), ("evidence", "Evidence"), ("type", "Type")]:
            if q[key] != row[csv_key]:
                csv_mismatches.append({"row": index, "id": q["id"], "field": key})
    result_path = ROOT / "logs/Default_output.csv"
    with result_path.open(encoding="utf-8-sig", newline="") as stream:
        results = list(csv.DictReader(stream))
    source_order_matches = len(results) == len(queries) and all(
        row["Question"] == q["question"] and row["Gold Answer"] == q["answer"]
        for q, row in zip(queries, results))
    result_by_type = {}
    if source_order_matches:
        for label in sorted({q["type"] for q in queries}):
            rows = [(q, row) for q, row in zip(queries, results) if q["type"] == label]
            metrics = [score(row["minirag"], q["answer"])[:2] if row["minirag"].strip() not in {"", "Error"} else (0, 0)
                       for q, row in rows]
            result_by_type[label] = {"n": len(rows), "EM": sum(x[0] for x in metrics)/len(rows),
                                     "token_F1": sum(x[1] for x in metrics)/len(rows)}
    multi = [entry for entry in mapping.values() if entry["type"] == "Multi"]
    pairs = [pair for entry in multi for pair in entry["support_entity_connectivity"]]
    normalized_nodes = defaultdict(list)
    for node in graph:
        normalized_nodes[node.strip().strip('"').strip()].append(node)
    quote_variants = {key: nodes for key, nodes in normalized_nodes.items() if len(nodes) > 1}
    quote_variants_cross_component = {key: nodes for key, nodes in quote_variants.items()
                                     if len({component_of[n] for n in nodes}) > 1}
    vectorized_nodes = {row["entity_name"] for row in read(storage / "vdb_entities_name.json")["data"]}
    file_paths = [query_path, qa / "query_set.csv", qa / "prepared_queries.json", graph_path, chunks_path, docs_path,
                  storage / "kv_store_doc_status.json", result_path,
                  *[storage / name for name in ["vdb_chunks.json", "vdb_entities.json", "vdb_entities_name.json", "vdb_relationships.json"]]]
    hashes = {p.relative_to(ROOT).as_posix(): {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size}
              for p in file_paths}
    stats = {
        "method": "Executed read-only offline audit; no model calls; observed undirected GraphML entity connectivity is not gold relation truth.",
        "queries": {"total": len(queries), "types": distribution(q["type"] for q in queries), "summary_count": sum(q["type"].lower() == "summary" for q in queries),
                    "nonempty_answer_count": sum(bool(str(q.get("answer", "")).strip()) for q in queries),
                    "non_null_answer_count": sum(q["type"] != "Null" and bool(str(q.get("answer", "")).strip()) for q in queries),
                    "non_null_evidence_annotation_count": sum(q["type"] != "Null" and q.get("evidence") not in (None, "", "N/A") for q in queries),
                    "fully_resolved_non_null_evidence_count": sum(e["all_evidence_resolved"] for e in mapping.values()),
                    "non_null_raw_support_references": sum(len(e["evidence_units"]) for e in mapping.values() if e["type"] != "Null"),
                    "non_null_unique_valid_support_references_within_query": sum(len({ev["timestamp"] for ev in e["evidence_units"] if ev["timestamp"]}) for e in mapping.values() if e["type"] != "Null"),
                    "globally_distinct_support_docs": len({did for e in mapping.values() for did in e["doc_ids"]}),
                    "unique_questions": len({q["question"] for q in queries}), "duplicates": duplicates,
                    "json_fields": sorted(set().union(*(q.keys() for q in raw_queries.values()))),
                    "normalized_fields": sorted(set().union(*(q.keys() for q in queries))), "csv_fields": list(csv_rows[0]),
                    "csv_rows": len(csv_rows), "csv_mismatches": csv_mismatches,
                    "prepared_equals_normalized_json": prepared == queries, "anomalies": anomalies},
        "corpus": {"raw_txt_files": len(raw_paths), "indexed_full_docs": len(docs), "chunks": len(chunks),
                   "full_docs_missing_raw_hash_mapping": sorted(set(docs) - set(raw_contents)),
                   "raw_files_missing_index": sorted(set(raw_contents) - set(docs)),
                   "raw_full_doc_content_mismatches": [did for did in docs if did in raw_contents and docs[did]["content"] != raw_contents[did]],
                   "chunks_per_doc": distribution(len(by_doc[did]) for did in docs),
                   "time_headers_per_doc": distribution(len(re.findall(r"^\s*Time:", d["content"], re.M)) for d in docs.values()),
                   "timestamp_count": len(raw_times), "duplicate_timestamp_documents": {str(k): v for k, v in raw_times.items() if len(v)>1},
                   "doc_status_counts": distribution(x["status"] for x in read(storage / "kv_store_doc_status.json").values())},
        "graph": {"nodes": graph.number_of_nodes(), "edges": graph.number_of_edges(), "directed": graph.is_directed(),
                  "connected_components": len(components), "component_sizes": [len(c) for c in components],
                  "isolated_nodes": list(nx.isolates(graph)), "density": nx.density(graph),
                  "self_loops": list(nx.selfloop_edges(graph)),
                  "quote_whitespace_variant_groups": quote_variants,
                  "quote_whitespace_variant_cross_component_groups": quote_variants_cross_component,
                  "unvectorized_node_count": len(set(graph) - vectorized_nodes),
                  "unvectorized_nodes": sorted(set(graph) - vectorized_nodes),
                  "dangling_node_source_refs": dangling_node_sources, "dangling_edge_source_refs": dangling_edge_sources,
                  "chunks_with_no_node_source_refs": sorted(set(chunks) - set(chunk_entities)),
                  "node_attribute_keys": sorted(set().union(*(a.keys() for _, a in graph.nodes(data=True)))),
                  "edge_attribute_keys": sorted(set().union(*(a.keys() for _, _, a in graph.edges(data=True))))},
        "multi_support": {"n": len(multi), "raw_annotation_unit_counts": distribution(len(e["evidence_units"]) for e in multi),
                          "unique_full_doc_counts": distribution(len(e["doc_ids"]) for e in multi),
                          "mapped_chunk_counts": distribution(len(e["chunk_ids"]) for e in multi),
                          "all_evidence_resolved": sum(e["all_evidence_resolved"] for e in multi),
                          "all_support_pairs_graph_connected": sum(bool(e["support_entity_connectivity"]) and all(p["connected"] for p in e["support_entity_connectivity"]) for e in multi),
                          "all_support_pairs_share_entity": sum(bool(e["support_entity_connectivity"]) and all(p["shared_entities"] for p in e["support_entity_connectivity"]) for e in multi),
                          "pair_count": len(pairs), "connected_pairs": sum(p["connected"] for p in pairs),
                          "distinct_timestamp_pair_count": sum(p["timestamps"][0] != p["timestamps"][1] for p in pairs),
                          "total_unique_support_doc_references": sum(len(e["doc_ids"]) for e in multi),
                          "mean_unique_support_docs": sum(len(e["doc_ids"]) for e in multi) / len(multi),
                          "disconnected_query_ids": [e["id"] for e in multi if any(not p["connected"] for p in e["support_entity_connectivity"])],
                          "pair_minimum_entity_distance": distribution(str(p["minimum_entity_edge_distance"]) for p in pairs)},
        "vectors": {name: {"embedding_dim": (v := read(storage / name)).get("embedding_dim"), "rows": len(v["data"]),
                           "row_fields": sorted(v["data"][0])}
                    for name in ["vdb_chunks.json", "vdb_entities.json", "vdb_entities_name.json", "vdb_relationships.json"]},
        "existing_answers": {"path": result_path.relative_to(ROOT).as_posix(), "n": len(results), "source_order_matches": source_order_matches,
                             "error_answers": sum(row["minirag"].strip() == "Error" for row in results),
                             "empty_answers": sum(not row["minirag"].strip() for row in results), "lexical_by_type": result_by_type,
                             "trace_limitation": "CSV stores answers only; no original selected chunks, context or path trace. Do not infer retrieval recall from it."},
        "input_hashes": hashes,
    }
    save("support_mapping.json", mapping)
    save("dataset_statistics.json", stats)
    save("raw_file_sha256.json", raw_manifest)
    examples = []
    for qid in ["0", "5", "32", "55", "73", "297"]:
        entry = mapping[qid]
        examples.append(dict(entry,
            supporting_documents=[{"doc_id": did, "raw_paths": doc_raw_paths[did], "content": docs[did]["content"]} for did in entry["doc_ids"]],
            gold_mapped_chunks=[{"chunk_id": cid, **chunks[cid]} for cid in entry["chunk_ids"]],
            existing_answer=results[int(qid)]["minirag"] if source_order_matches else None,
            actual_retrieved_chunks=None, actual_query_paths=None,
            trace_status="N/A: original answer CSV has no retrieval traces; gold_mapped_chunks are NOT observed retrieved chunks."))
    save("dataset_examples.json", examples)
    # Standalone table, without gold answers as retrieval inputs.
    with (OUT / "multi_support_connectivity.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["query_id", "timestamp_a", "timestamp_b", "connected", "min_entity_edge_distance", "shared_entities"])
        writer.writeheader()
        for entry in multi:
            for pair in entry["support_entity_connectivity"]:
                writer.writerow({"query_id": entry["id"], "timestamp_a": pair["timestamps"][0], "timestamp_b": pair["timestamps"][1],
                                 "connected": pair["connected"], "min_entity_edge_distance": pair["minimum_entity_edge_distance"],
                                 "shared_entities": json.dumps(pair["shared_entities"], ensure_ascii=False)})
    print(json.dumps({"queries": len(queries), "types": stats["queries"]["types"], "docs": len(docs), "chunks": len(chunks),
                      "nodes": graph.number_of_nodes(), "edges": graph.number_of_edges(), "components": len(components),
                      "multi_support": stats["multi_support"], "anomalies": anomalies}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
