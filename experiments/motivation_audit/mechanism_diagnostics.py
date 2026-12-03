"""Read-only diagnostics of native type matching and observed clean trace stages.

No retrieval is run, no model is called, and gold is used only to score recorded
source coverage after retrieval. This script tolerates a partially completed run;
rerun it after all parser receipts and clean traces are available.
"""
import ast
import asyncio
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import statistics

import networkx as nx

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ratio(n, d):
    return n / d if d else None


def native_methods():
    """Compile the original two storage method ASTs without importing MiniRAG."""
    source = ROOT / "minirag/kg/networkx_impl.py"
    cls = next(n for n in ast.parse(source.read_text(encoding="utf-8")).body
               if isinstance(n, ast.ClassDef) and n.name == "NetworkXStorage")
    env = {"asyncio": asyncio}
    for name in ["get_types", "get_node_from_types"]:
        method = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
        method.returns = None
        for arg in method.args.args:
            arg.annotation = None
        exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), str(source), "exec"), env)
    class ReadOnlyGraph:
        def __init__(self, graph):
            self._graph = graph
        async def get_node(self, name):
            return self._graph.nodes.get(name)
    ReadOnlyGraph.get_types = env["get_types"]
    ReadOnlyGraph.get_node_from_types = env["get_node_from_types"]
    return ReadOnlyGraph


def coverage(cids, gold_docs, chunks):
    selected_docs = {chunks[cid]["full_doc_id"] for cid in cids if cid in chunks}
    hits = selected_docs & gold_docs
    return {"chunk_count": len(set(cids)), "document_count": len(selected_docs),
            "gold_document_hits": sorted(hits), "gold_document_misses": sorted(gold_docs - hits),
            "recall": ratio(len(hits), len(gold_docs)), "all_gold_covered": hits == gold_docs,
            "unknown_chunk_ids": sorted(set(cids) - set(chunks))}


async def main():
    graph_path = ROOT / "LiHua-World-bge-m3/graph_chunk_entity_relation.graphml"
    graph = nx.read_graphml(graph_path)
    chunks = read(ROOT / "LiHua-World-bge-m3/kv_store_text_chunks.json")
    docs = read(ROOT / "LiHua-World-bge-m3/kv_store_full_docs.json")
    support = read(OUT / "support_mapping.json")
    expected = {qid for qid, q in support.items() if q["type"] == "Multi"}
    adapter = native_methods()(graph)
    pool, pool_original = await adapter.get_types()
    pool_set = set(pool)
    stored_counts = Counter(d["entity_type"] for _, d in graph.nodes(data=True))
    native_match_counts = Counter(d["entity_type"].strip('"') for _, d in graph.nodes(data=True))
    parser_rows, parser_skipped, fingerprints = [], [], {}
    current_receipts = {}
    receipt_paths = sorted((OUT / "query_parsing_authorized").glob("*.json"), key=lambda p: p.name)
    for path in receipt_paths:
        if not path.stem.isdigit():
            continue
        item = read(path)
        fingerprints[str(path.relative_to(ROOT))] = sha(path)
        if item.get("status") != "returned":
            parser_skipped.append({"id": path.stem, "status": item.get("status")})
            continue
        assert path.stem in expected and str(item["query_id"]) == path.stem
        assert item["question"] == support[path.stem]["question"]
        parsed = item["parsed"]
        types = parsed.get("answer_type_keywords", [])
        assert isinstance(types, list) and all(isinstance(t, str) for t in types)
        native_nodes = await adapter.get_node_from_types(types)
        by_keyword = {t: sum(d["entity_type"].strip('"') == t for _, d in graph.nodes(data=True)) for t in types}
        # Cardinalities only: these normalizations are NOT used to rerun retrieval.
        case_aligned_count = sum(d["entity_type"].strip('"').lower() in {t.lower() for t in types}
                                 for _, d in graph.nodes(data=True))
        fully_aligned_count = sum(d["entity_type"].strip('"').lower() in {t.strip('"').lower() for t in types}
                                  for _, d in graph.nodes(data=True))
        parser_rows.append({"id": path.stem, "question": item["question"], "answer_type_keywords": types,
                            "maybe_answer_count": len(native_nodes), "matches_per_keyword": by_keyword,
                            "case_aligned_cardinality_only": case_aligned_count,
                            "case_and_quote_aligned_cardinality_only": fully_aligned_count,
                            "keyword_in_exact_lowercase_type_pool": {t: t in set(item["type_pool"]) for t in types},
                            "receipt_type_pool_matches_native_set": set(item["type_pool"]) == pool_set,
                            "receipt_exposed_keywords_equal_parsed": item.get("answer_type_keywords") == types})
        current_receipts[path.stem] = item
    by_id = {row["id"]: row for row in parser_rows}
    trace_rows, trace_errors = [], []
    trace_schemas = Counter()
    for path in sorted((OUT / "traces/clean").glob("*.json.gz"), key=lambda p: p.name):
        qid = path.name.removesuffix(".json.gz")
        if qid not in expected:
            trace_errors.append({"file": str(path.relative_to(ROOT)), "reason": "unexpected_query_id"})
            continue
        try:
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                trace = json.load(stream)
        except (OSError, EOFError, json.JSONDecodeError) as exc:
            # An active worker can be writing a trace; do not consume partial bytes.
            trace_errors.append({"file": str(path.relative_to(ROOT)), "reason": repr(exc)})
            continue
        fingerprints[str(path.relative_to(ROOT))] = sha(path)
        assert str(trace["id"]) == qid and trace["question"] == support[qid]["question"]
        required = {"scored_paths", "last_paths", "anchor_chunks", "selected_chunk_ids"}
        assert required <= set(trace)
        trace_schemas[tuple(sorted(trace.keys()))] += 1
        scored = trace["scored_paths"]
        path_entries = [p for row in scored.values() for p in row["Path"]]
        assert all(isinstance(p, list) and len(p) == 2 and isinstance(p[0], list) and isinstance(p[1], list) for p in path_entries)
        anchors = trace["anchor_chunks"]
        assert all(isinstance(a["Path"], list) and all(isinstance(cid, str) for cid in a["Path"]) for a in anchors.values())
        anchor_cids = {cid for row in anchors.values() for cid in row["Path"]}
        all_nodes = set(scored) | {n for p, _ in path_entries for n in p}
        last_nodes = set(trace["last_paths"]) | {n for p in trace["last_paths"].values() for n in p}
        def node_sources(nodes):
            return {cid for node in nodes if node in graph for cid in graph.nodes[node].get("source_id", "").split("<SEP>") if cid}
        gold_docs = set(support[qid]["doc_ids"])
        stages = {"all_candidate_path_node_sources": coverage(node_sources(all_nodes), gold_docs, chunks),
                  "last_path_node_sources_with_fallback_anchors": coverage(node_sources(last_nodes), gold_docs, chunks),
                  "anchor_chunks_before_final_ranking": coverage(anchor_cids, gold_docs, chunks),
                  "selected_after_top30": coverage(trace["selected_chunk_ids"], gold_docs, chunks)}
        anchor_hits = set(stages["anchor_chunks_before_final_ranking"]["gold_document_hits"])
        selected_hits = set(stages["selected_after_top30"]["gold_document_hits"])
        all_hits = set(stages["all_candidate_path_node_sources"]["gold_document_hits"])
        last_hits = set(stages["last_path_node_sources_with_fallback_anchors"]["gold_document_hits"])
        final_not_in_anchor = set(trace["selected_chunk_ids"]) - anchor_cids
        current = current_receipts.get(qid)
        parsed_matches = bool(current and trace["answer_type_keywords"] == current["parsed"].get("answer_type_keywords", [])
                              and trace["entities_from_query"] == current["entities_from_query"])
        row = {"id": qid, "question": trace["question"], "gold_doc_ids": sorted(gold_docs),
               "answer_type_keywords": trace["answer_type_keywords"], "maybe_answer_count": by_id.get(qid, {}).get("maybe_answer_count"),
               "trace_matches_current_native_parser": parsed_matches,
               "path_count": len(path_entries), "anchor_count": len(scored),
               "last_paths_record_count": len(trace["last_paths"]),
               "nonempty_last_paths_count": sum(bool(p) for p in trace["last_paths"].values()),
               "path_type_score_zero_count": sum(p[1][0] == 0 for p in path_entries if p[1]),
               "path_type_score_nonzero_count": sum(p[1][0] != 0 for p in path_entries if p[1]),
               "stages": stages,
               "gold_docs_lost_candidate_sources_to_last_sources": sorted(all_hits - last_hits),
               "gold_docs_lost_last_sources_to_anchor_chunks": sorted(last_hits - anchor_hits),
               "gold_docs_lost_anchor_chunks_to_top30": sorted(anchor_hits - selected_hits),
               "selected_chunk_ids_outside_anchor_chunks": sorted(final_not_in_anchor),
               "selected_chunk_count": len(trace["selected_chunk_ids"]),
               "selected_chunk_ids": trace["selected_chunk_ids"]}
        trace_rows.append(row)
    valid_rows = [row for row in trace_rows if row["trace_matches_current_native_parser"]]
    stage_names = ["all_candidate_path_node_sources", "last_path_node_sources_with_fallback_anchors", "anchor_chunks_before_final_ranking", "selected_after_top30"]
    stage_summary = {name: {"mean_document_recall": statistics.mean(row["stages"][name]["recall"] for row in valid_rows) if valid_rows else None,
                            "all_gold_covered_query_count": sum(row["stages"][name]["all_gold_covered"] for row in valid_rows),
                            "total_gold_document_hits": sum(len(row["stages"][name]["gold_document_hits"]) for row in valid_rows)}
                     for name in stage_names}
    summary = {"returned_parser_receipts": len(parser_rows), "expected_multi_queries": len(expected),
               "zero_maybe_answer_query_count": sum(row["maybe_answer_count"] == 0 for row in parser_rows),
               "zero_maybe_answer_ratio": ratio(sum(row["maybe_answer_count"] == 0 for row in parser_rows), len(parser_rows)),
               "zero_native_but_positive_case_aligned_cardinality": sum(row["maybe_answer_count"] == 0 and row["case_aligned_cardinality_only"] > 0 for row in parser_rows),
               "zero_native_but_positive_case_quote_aligned_cardinality": sum(row["maybe_answer_count"] == 0 and row["case_and_quote_aligned_cardinality_only"] > 0 for row in parser_rows),
               "native_maybe_answer_count_distribution": dict(Counter(str(row["maybe_answer_count"]) for row in parser_rows)),
               "readable_clean_traces": len(trace_rows), "traces_matching_native_parser": len(valid_rows),
               "candidate_path_count_total": sum(row["path_count"] for row in valid_rows),
               "candidate_path_count_min": min((row["path_count"] for row in valid_rows), default=None),
               "candidate_path_count_max": max((row["path_count"] for row in valid_rows), default=None),
               "candidate_path_count_mean": statistics.mean(row["path_count"] for row in valid_rows) if valid_rows else None,
               "path_type_score_zero_count": sum(row["path_type_score_zero_count"] for row in valid_rows),
               "path_type_score_nonzero_count": sum(row["path_type_score_nonzero_count"] for row in valid_rows),
               "stage_coverage": stage_summary,
               "queries_losing_gold_at_top30": [row["id"] for row in valid_rows if row["gold_docs_lost_anchor_chunks_to_top30"]],
               "total_gold_doc_references_lost_at_top30": sum(len(row["gold_docs_lost_anchor_chunks_to_top30"]) for row in valid_rows),
               "queries_with_selected_chunks_outside_anchor_pool": [row["id"] for row in valid_rows if row["selected_chunk_ids_outside_anchor_chunks"]]}
    chosen = []
    for criterion in [lambda r: r["id"] == "0", lambda r: r["gold_docs_lost_anchor_chunks_to_top30"],
                      lambda r: r["gold_docs_lost_last_sources_to_anchor_chunks"], lambda r: r["id"] == "5"]:
        for row in valid_rows:
            if criterion(row) and row["id"] not in chosen:
                chosen.append(row["id"])
                break
    examples = []
    for qid in chosen:
        row = next(r for r in valid_rows if r["id"] == qid)
        examples.append({**row, "gold_answer": support[qid]["gold_answer"],
                         "gold_evidence_raw": support[qid]["raw_evidence"],
                         "source_documents": [{"doc_id": did, "raw_paths": [p for ev in support[qid]["evidence_units"] if did in ev["doc_ids"] for p in ev["raw_paths"]],
                                               "content": docs[did]["content"]} for did in support[qid]["doc_ids"]]})
    result = {"created_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "Offline diagnosis of observed native receipts and clean traces only. Source coverage is not factual entailment. Gold never affects retrieval.",
              "summary": summary, "native_type_pool": sorted(pool), "original_type_pool": sorted(pool_original),
              "stored_entity_type_counts": dict(stored_counts), "native_stripped_type_match_counts": dict(native_match_counts),
              "schema": {"parser_receipt_keys": sorted(next(iter(current_receipts.values())).keys()) if current_receipts else [],
                         "trace_key_sets": [{"keys": list(k), "count": n} for k, n in trace_schemas.items()],
                         "scored_paths": "anchor -> {Score:float, Path:[[node_id_list,[answer_type_count,edge_vote_count]], ...]}",
                         "last_paths": "anchor -> node_id_list (last insertion-order scored path; empty for fallback)",
                         "anchor_chunks": "anchor -> {Score:float, Path:[chunk_id,...]} after native path2chunk",
                         "selected_chunk_ids": "list[chunk_id] after native kwd2chunk; top_k/2 = 30"},
              "missing_returned_parser_ids": sorted(expected - set(by_id), key=int),
              "missing_clean_trace_ids": sorted(expected - {r["id"] for r in trace_rows}, key=int),
              "failed_or_unreturned_receipts": parser_skipped, "trace_read_errors": trace_errors,
              "parser_per_query": sorted(parser_rows, key=lambda r: int(r["id"])),
              "trace_per_query": sorted(trace_rows, key=lambda r: int(r["id"])), "examples": examples,
              "input_sha256": {**fingerprints, str(graph_path.relative_to(ROOT)): sha(graph_path)},
              "limitations": ["Partial snapshots must be regenerated after remaining receipts/traces finish.",
                              "Case/quote alignment cardinalities diagnose an interface mismatch; no altered matcher or retrieval algorithm is run.",
                              "Candidate/last path node source union is a broad provenance envelope; it does not assert relation truth or that every source is selected by path2chunk.",
                              "Loss between clean anchor candidates and selected top30 establishes ranking-stage omission only; it does not identify false edges as its cause.",
                              "Generated answers are not generated or evaluated by this script."]}
    (OUT / "mechanism_diagnostics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# 原生类型匹配与干净检索阶段诊断", "", "## Material Passport", "",
             f"离线只读诊断；快照生成时间 {result['created_utc']}。执行 `python experiments/motivation_audit/mechanism_diagnostics.py`。未调用 API、重跑检索或修改算法。尚在运行时可反复重跑，以下分母均为本次实际读到的文件数。", "",
             "## 实际 schema 与类型接口", "",
             "已读取 `query_parsing_authorized/*.json` 的 `parsed.answer_type_keywords`（仅数字 ID、status=returned）；不是人工类型预测。原生 `get_types` 返回 `entity_type.lower()`，保留引号；原生 `get_node_from_types` 只 `strip('\\\"')`，随后按 Python 大小写敏感成员测试比较关键词，不调用 lower。两方法从当前 `networkx_impl.py` AST 原样加载运行，仅用只读图适配器提供 get_node。", "",
             "对应源码：`minirag/kg/networkx_impl.py:148` get_types、`:160` get_node_from_types；`minirag/operate.py:1311` 用其生成 maybe_answer_list；`minirag/utils.py:404` cal_path_score_list 统计路径上的答案类型节点。", "",
             f"本次已返回解析 {len(parser_rows)}/{len(expected)} 题；maybe_answer_count=0 的 {summary['zero_maybe_answer_query_count']} 题（比例 {summary['zero_maybe_answer_ratio']}）。原始计数分布：`{summary['native_maybe_answer_count_distribution']}`。", "",
             f"其中原生零匹配、仅大小写对齐后有候选的 {summary['zero_native_but_positive_case_aligned_cardinality']} 题；大小写及引号都对齐后有候选的 {summary['zero_native_but_positive_case_quote_aligned_cardinality']} 题。这是集合基数诊断，未用这些替代集合重新打分或检索，不能声称修正后的性能收益。", "",
             "| 原存储类型 | 节点数 | 原生去引号后的比较值 |", "|---|---:|---|"]
    lines += [f"| `{k}` | {n} | `{k.strip(chr(34))}` |" for k, n in stored_counts.most_common()]
    lines += ["", "## 真实 clean trace 的阶段覆盖", "",
              "本次仅汇总字段与当前原生 parser receipts 一致的 trace；不兼容项留在 JSON 中逐项披露。trace 的 scored_paths.Path 是 `[节点路径, [类型计数, 边投票计数]]` 列表；last_paths 为每 anchor 最后一个插入顺序路径；anchor_chunks.Path 已是原生 path2chunk 输出 Chunk 列表；selected_chunk_ids 是 kwd2chunk 的最终输出。", "",
              f"可读 trace {len(trace_rows)}，与当前解析一致 {len(valid_rows)}。候选路径总数 {summary['candidate_path_count_total']}，每题最小/最大/平均 {summary['candidate_path_count_min']}/{summary['candidate_path_count_max']}/{summary['candidate_path_count_mean']}；类型计分为0/非0的路径数 {summary['path_type_score_zero_count']}/{summary['path_type_score_nonzero_count']}。", "",
              "| 阶段 | 平均 Gold 文档 Recall | 全部支持文档覆盖题数 | Gold 文档命中引用总数 |", "|---|---:|---:|---:|"]
    labels = {"all_candidate_path_node_sources": "候选路径全部节点 source 并集（宽泛来源包络）",
              "last_path_node_sources_with_fallback_anchors": "last_paths 节点及 fallback anchor source 并集",
              "anchor_chunks_before_final_ranking": "path2chunk 输出 anchor Chunk 候选",
              "selected_after_top30": "kwd2chunk 最终 top30"}
    for name in stage_names:
        s = stage_summary[name]
        lines.append(f"| {labels[name]} | {s['mean_document_recall']} | {s['all_gold_covered_query_count']}/{len(valid_rows)} | {s['total_gold_document_hits']} |")
    lines += ["", f"在 anchor Chunk 候选已存在、最终 top30 遗漏至少一份 Gold 文档的题有 {len(summary['queries_losing_gold_at_top30'])} 条，ID=`{summary['queries_losing_gold_at_top30']}`；共丢失 {summary['total_gold_doc_references_lost_at_top30']} 次 Gold 文档引用。", "",
              "节点来源并集只表示可能关联到的原文范围，不能当成真正送入下一阶段的 Chunk；路径来源到 anchor_chunks 的差异还混合原生来源过滤、max_chunks 和路径映射。anchor_chunks→selected 的遗漏发生在最终合并排序阶段，但这是干净图诊断，不能据此归因于错误边。文档命中只需选中任意一块，也不等同答题句命中。", "",
              "源码依据：`minirag/operate.py:1124` path2chunk；`:1220` kwd2chunk；`:1377` 调用，`chunk_nums=int(top_k/2)`，本实验 top_k=60。", "",
              "## 真实题目与原文示例", ""]
    for example in examples:
        lines += [f"### Q{example['id']}", "", example["question"], "", f"Gold=`{example['gold_answer']}`；原标注=`{example['gold_evidence_raw']}`。", "",
                  f"原生 maybe_answer_count={example['maybe_answer_count']}；候选路径 {example['path_count']}，last_paths 非空 {example['nonempty_last_paths_count']}。anchor 候选/最终文档 Recall={example['stages']['anchor_chunks_before_final_ranking']['recall']}/{example['stages']['selected_after_top30']['recall']}。最终排名阶段遗漏文档：`{example['gold_docs_lost_anchor_chunks_to_top30']}`。", ""]
        for doc in example["source_documents"]:
            excerpt = doc["content"][:400].replace("\n", " ")
            lines += [f"- `{doc['doc_id']}`，原路径 `{doc['raw_paths']}`：{excerpt}" ]
        lines += ["", "完整原文、逐题阶段命中文档及遗漏文档见同名 JSON；这些是来源覆盖审计，未判断每条关系的事实支持，也没有新增答案生成。", ""]
    lines += ["## 完成度与可复现边界", "", f"尚无成功 parser 的 ID：`{result['missing_returned_parser_ids']}`。尚无完整 clean trace 的 ID：`{result['missing_clean_trace_ids']}`。", "",
              "成功 receipts 和每个 trace 记录 SHA256。进行中的文件可能尚未写完整，该项列入 trace_read_errors 后跳过，不被当作零分。完成后重跑脚本即可使用完整分母。"]
    (OUT / "mechanism_diagnostics.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
