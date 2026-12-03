"""Phase 2 Complete Prototype: Graph-Grounded Prune-MiniRAG (max_depth=2).

Full Prune-MiniRAG Closed Loop:
Step 0 (Root Fast Path):
  MiniRAG heterogeneous graph retrieval (submodular edge coverage) -> fast leaf extraction & answer
  -> Confidence-Guided Pruning Gate (token_confidence >= tau AND no missing_info):
     - If PASS: Early-prune and return immediately (preserves MiniRAG low latency on easy queries).
Step 1 (Adaptive Forced Decomposition on Low Confidence):
  - If FAIL: Decompose into 2 atomic, physically isolated sub-queries (strictly separating distinct
    events/actions/comparisons such as before/after, lunch vs dinner, etc.).
Step 2 (Isolated MiniRAG Subgraph Retrieval + Entity Node Fallback):
  - Each branch runs independent MiniRAG graph retrieval (physical context isolation) and extracts
    compact structured evidence cards.
  - If a branch still has low confidence and missing_info, triggers Entity-Node fine-grained
    graph retrieval using refined anchor entities.
Step 3 (Bottom-Up Structured Evidence Backtracing):
  - Root aggregator compares verified timestamps, entities, and statuses across branches to
    produce a concise, fully-supported final answer.

Strict isolation:
- Does NOT modify minirag/ core code or frozen experiment artifacts.
- Supports --qids all for full 66-question benchmark with full caching and 429 backoff.
"""

import argparse
import asyncio
from datetime import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import json_repair
import model_config
from minirag.base import QueryParam
from minirag.operate import _build_mini_query_context
from minirag.prompt import PROMPTS
from run_prototype import (
    call_chat,
    extract_json_block,
    load_api_config,
    read_json,
    write_json,
)

OUT_ROOT = Path(__file__).resolve().parent / "runs"

DECOMPOSE_SYSTEM = """You are a query decomposition controller for a multi-hop GraphRAG tree (PruneRAG).
The single-turn retrieval attempt had low confidence or missing evidence. You MUST decompose the question into 2 independent, atomic sub-queries targeting the two distinct events, actions, or entities involved so each can be retrieved separately without context interference.

Output STRICT JSON:
{
  "decomposable": true or false,
  "sub_queries": ["atomic sub-query 1", "atomic sub-query 2"],
  "reasoning": "brief reason"
}

STRICT RULES:
1. NEVER assume two events mentioned in a "before"/"after" or multi-action question happened in the same conversation! Even if the same two people are involved (e.g., "tell X about lunch arrangement" AND "agree to have dinner with X"), ALWAYS set "decomposable": true and split them into 2 separate sub-queries so graph retrieval searches each event independently.
2. Make each sub-query self-contained with explicit entity names and ask for the exact timestamp, participants, and outcome/status.
3. Only set "decomposable": false if the question genuinely asks about a single indivisible atomic fact about one entity."""

LEAF_EXTRACT_SYSTEM = """You are a leaf-node evidence extractor for GraphRAG Bottom-Up Backtracing.
Given ONE focused query and its retrieved Entities + Sources, extract concise structured evidence cards that directly address the query.

Output STRICT JSON:
{
  "sub_query": "the query",
  "leaf_answer": "concise 1-2 sentence direct answer with exact dates/timestamps if found",
  "evidence_cards": [
    {
      "target_entity": "main entity/participants",
      "event": "exact event matching the query",
      "timestamp": "exact timestamp from source (e.g. 2026-01-12 18:00) or null",
      "status": "completed_or_confirmed | planned_or_scheduled | agreed | declined | inquired_or_reminded | unknown",
      "source_id": "integer source id from Sources table",
      "witness": "very short verbatim quote or exact paraphrase from that source"
    }
  ],
  "missing_info": "null if ALL parts of the query are explicitly witnessed; otherwise briefly state what event/date/fact is missing",
  "fallback_entities": ["1-2 refined entity/event keywords for fine-grained retrieval if missing_info is not null"]
}

Strict rules:
- Focus ONLY on sources that match the EXACT event in the query (do not confuse similar events on other dates).
- Include ALL distinct occurrences if the event happened multiple times, with their exact timestamps and status (e.g., agreed vs declined).
- If the query mentions TWO events (e.g., A before/after B) and only ONE is found in Sources, you MUST set missing_info to name the missing event."""

ROOT_BACKTRACE_SYSTEM = """You are the root-node aggregator for Graph-Grounded Prune-MiniRAG Bottom-Up Backtracing.
You receive the original question and the structured leaf results (answers + timestamped evidence cards) from each independently retrieved branch.

Follow these strict rules:
1. Verify that each branch's evidence cards match the EXACT event, participants, and status asked by the original question.
2. For temporal-order questions ("before" / "after"), directly compare the verified timestamps from Branch 1 and Branch 2. Do NOT require a causal link when the question only asks about chronological order.
3. For duration/threshold questions, compute the exact day/week difference from the verified timestamps.
4. Distinguish clearly between "agreed/confirmed/completed" vs "declined" vs "planned/reminded".
5. Write a concise, direct final answer (2-4 sentences) grounded ONLY in the branch evidence cards, citing exact dates and branch/source IDs (e.g., [B1-S0], [B2-S3]).
6. Do NOT invent facts outside the branch evidence cards."""


def is_missing(val) -> bool:
    if val is None:
        return False
    s = str(val).strip().lower()
    return s not in ("", "null", "none", "n/a", "no")


def needs_multi_event_coverage(question: str) -> bool:
    q = question.lower()
    markers = (" before ", " after ", " more than ", " less than ", " between ", " earlier ", " later ", " how many days ", " how long ")
    return any(m in q for m in markers)


def distinct_card_timestamps(leaf_obj) -> int:
    if not isinstance(leaf_obj, dict):
        return 0
    cards = leaf_obj.get("evidence_cards") or []
    ts = set()
    for c in cards:
        if isinstance(c, dict):
            t = str(c.get("timestamp") or "").strip()
            if t and t.lower() not in ("null", "none", "unknown"):
                ts.add(t)
    return len(ts)


def parse_card_datetime(ts_str: str):
    if not ts_str:
        return None
    s = str(ts_str).strip().replace("_", " ").replace("T", " ")
    m = re.search(r"(\d{4})[-/]?(\d{2})[-/]?(\d{2})(?:\s+(\d{1,2}):(\d{2}))?", s)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hh = int(m.group(4)) if m.group(4) is not None else 0
    mm = int(m.group(5)) if m.group(5) is not None else 0
    try:
        return datetime(y, mo, d, hh, mm)
    except ValueError:
        return None


def compute_temporal_facts(backtrace_payload: list[dict]) -> list[str]:
    """Deterministic symbolic temporal arithmetic over structured evidence cards."""
    events = []
    seen = set()
    for b in backtrace_payload:
        bid = b.get("branch_id", "B")
        for key in ("leaf_result", "entity_fallback_result"):
            res = b.get(key)
            if not isinstance(res, dict):
                continue
            for idx, c in enumerate(res.get("evidence_cards") or []):
                if not isinstance(c, dict):
                    continue
                dt = parse_card_datetime(c.get("timestamp"))
                if dt is None:
                    continue
                ev = str(c.get("event") or "")[:90]
                sig = (dt.isoformat(), ev[:40])
                if sig in seen:
                    continue
                seen.add(sig)
                events.append((dt, f"{bid}-C{idx}", c.get("timestamp"), ev))
    events.sort(key=lambda x: x[0])
    facts = []
    for i in range(len(events)):
        for j in range(i + 1, min(len(events), i + 5)):
            dt1, id1, raw1, ev1 = events[i]
            dt2, id2, raw2, ev2 = events[j]
            delta = dt2 - dt1
            total_hours = delta.total_seconds() / 3600.0
            days = delta.days
            rem_hours = round((delta.total_seconds() - days * 86400) / 3600.0, 2)
            exact_days = round(total_hours / 24.0, 3)
            rel = "SAME TIMESTAMP" if total_hours == 0 else f"BEFORE ({exact_days} days = {days}d {rem_hours}h earlier)"
            facts.append(
                f"[{id1} @ {raw1} ({ev1})] vs [{id2} @ {raw2} ({ev2})]: {id1} is {rel} than {id2}. "
                f"Note: {exact_days} days is STRICTLY > {days} days if rem_hours > 0."
            )
    return facts[:20]


async def mini_graph_retrieve(
    rag,
    query: str,
    base_url: str,
    model: str,
    api_key: str,
    *,
    top_k: int = 16,
    override_entities: list[str] | None = None,
    interval: float = 4.0,
):
    """Run MiniRAG heterogeneous graph retrieval with submodular edge coverage."""
    type_pool, _ = await rag.chunk_entity_relation_graph.get_types()
    if override_entities is None:
        kw_prompt = PROMPTS["minirag_query2kwd"].format(query=query, TYPE_POOL=type_pool)
        res = call_chat(
            base_url,
            model,
            api_key,
            "You are a precise keyword and entity extractor. Return valid JSON only.",
            kw_prompt,
            max_tokens=4096,
            json_mode=True,
        )
        if interval > 0:
            time.sleep(interval)
        kw_data = json_repair.loads(res["content"])
        if not isinstance(kw_data, dict):
            kw_data = {}
        type_keywords = kw_data.get("answer_type_keywords", [])
        entities_from_query = kw_data.get("entities_from_query", [])[:5]
    else:
        type_keywords = []
        entities_from_query = override_entities[:5]

    if not entities_from_query:
        entities_from_query = [query]

    qparam = QueryParam(
        mode="mini",
        only_need_context=True,
        top_k=top_k,
        mini_submodular_edge_coverage=True,
        mini_accumulate_path_sources=True,
    )
    context = await _build_mini_query_context(
        entities_from_query,
        type_keywords,
        query,
        rag.chunk_entity_relation_graph,
        rag.entities_vdb,
        rag.entity_name_vdb,
        rag.relationships_vdb,
        rag.chunks_vdb,
        rag.text_chunks,
        rag.embedding_func,
        qparam,
    )
    return {
        "entities_from_query": entities_from_query,
        "type_keywords": type_keywords,
        "context": context or "",
    }


async def run_prune_mini_single(
    rag,
    qid: str,
    question: str,
    base_url: str,
    model: str,
    api_key: str,
    *,
    conf_threshold: float = 0.85,
    root_top_k: int = 20,
    sub_top_k: int = 16,
    interval: float = 5.0,
    frozen_root_context: str | None = None,
):
    t_start = time.monotonic()
    retrieval_calls = 0

    # Step 0: Root Fast Path (Single-turn Retrieval + Graph/Event-Grounded Early Pruning)
    if frozen_root_context is not None:
        print("  [Root Fast Path] using frozen TinyBERT root context ...", flush=True)
        root_ret = {
            "entities_from_query": ["frozen_tinybert_root"],
            "type_keywords": [],
            "context": frozen_root_context,
        }
    else:
        print(f"  [Root Fast Path] retrieving top_k={root_top_k} ...", flush=True)
        root_ret = await mini_graph_retrieve(
            rag, question, base_url, model, api_key, top_k=root_top_k, interval=interval
        )
    retrieval_calls += 1

    root_leaf = call_chat(
        base_url,
        model,
        api_key,
        LEAF_EXTRACT_SYSTEM,
        f"Query:\n{question}\n\nRetrieved Graph & Sources:\n{root_ret['context']}",
        max_tokens=4096,
        request_logprobs=True,
        json_mode=True,
    )
    root_leaf_obj = extract_json_block(root_leaf["content"])
    if interval > 0:
        time.sleep(interval)

    root_conf = root_leaf["token_confidence"] or 0.0
    root_missing = is_missing(root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else "parse_error")
    has_cards = bool(isinstance(root_leaf_obj, dict) and root_leaf_obj.get("evidence_cards"))
    multi_event_q = needs_multi_event_coverage(question)
    n_distinct_ts = distinct_card_timestamps(root_leaf_obj)
    event_cov_ok = (n_distinct_ts >= 2) if multi_event_q else has_cards

    # Graph- & Event-Grounded Early Pruning Gate
    if root_conf >= conf_threshold and not root_missing and event_cov_ok:
        print(
            f"  [EARLY PRUNE] root_conf={root_conf:.3f} >= {conf_threshold}, "
            f"distinct_ts={n_distinct_ts} (multi={multi_event_q}) -> skip decomposition",
            flush=True,
        )
        early_payload = [{"branch_id": "B0", "sub_query": question, "leaf_result": root_leaf_obj}]
        temporal_facts = compute_temporal_facts(early_payload)
        agg_res = call_chat(
            base_url,
            model,
            api_key,
            ROOT_BACKTRACE_SYSTEM,
            (
                f"Original Question:\n{question}\n\n"
                f"Branch Leaf Results (Root Early-Pruned):\n"
                f"{json.dumps(early_payload, ensure_ascii=False, indent=2)}\n\n"
                f"Verified Symbolic Temporal Arithmetic (TRUST THESE EXACT CALCULATIONS):\n"
                f"{json.dumps(temporal_facts, ensure_ascii=False, indent=2)}"
            ),
            max_tokens=4096,
            request_logprobs=True,
        )
        return {
            "query_id": qid,
            "method": "prune_mini_depth2",
            "question": question,
            "early_pruned": True,
            "retrieval_calls": retrieval_calls,
            "root_fast_path": {
                "entities_from_query": root_ret["entities_from_query"],
                "root_leaf_confidence": root_conf,
                "root_missing": root_missing,
                "root_leaf_result": root_leaf_obj,
            },
            "decomposition": None,
            "branches": [],
            "answer": agg_res["content"],
            "root_token_confidence": agg_res["token_confidence"],
            "has_logprobs": agg_res["has_logprobs"],
            "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
        }

    # Step 1: Low-Confidence / Missing-Evidence Triggered Decomposition
    print(
        f"  [EXPAND] root_conf={root_conf:.3f}, missing={root_missing} -> triggering 2-way decomposition",
        flush=True,
    )
    dec_res = call_chat(
        base_url,
        model,
        api_key,
        DECOMPOSE_SYSTEM,
        (
            f"Question:\n{question}\n\n"
            f"Initial Attempt Missing Info:\n{root_leaf_obj.get('missing_info') if isinstance(root_leaf_obj, dict) else 'low confidence'}"
        ),
        max_tokens=4096,
        json_mode=True,
    )
    dec_obj = extract_json_block(dec_res["content"])
    if interval > 0:
        time.sleep(interval)

    sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
    branches = []

    if dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
        # Step 2: Isolated MiniRAG Graph Retrieval + Leaf Evidence Extraction per branch
        for idx, sq in enumerate(sub_queries[:2], start=1):
            print(f"  [Branch {idx}] sub_query: {sq}", flush=True)
            ret = await mini_graph_retrieve(
                rag, sq, base_url, model, api_key, top_k=sub_top_k, interval=interval
            )
            retrieval_calls += 1

            leaf_res = call_chat(
                base_url,
                model,
                api_key,
                LEAF_EXTRACT_SYSTEM,
                f"Sub-query:\n{sq}\n\nRetrieved Graph & Sources:\n{ret['context']}",
                max_tokens=4096,
                request_logprobs=True,
                json_mode=True,
            )
            leaf_obj = extract_json_block(leaf_res["content"])
            if interval > 0:
                time.sleep(interval)

            branch_record = {
                "branch_id": f"B{idx}",
                "sub_query": sq,
                "entities_from_query": ret["entities_from_query"],
                "type_keywords": ret["type_keywords"],
                "leaf_confidence": leaf_res["token_confidence"],
                "leaf_result": leaf_obj,
                "entity_fallback_used": False,
            }

            # Step 2b: Fine-grained Entity Node Fallback if branch still missing info
            b_missing = is_missing(leaf_obj.get("missing_info") if isinstance(leaf_obj, dict) else None)
            fb_ents = leaf_obj.get("fallback_entities") if isinstance(leaf_obj, dict) else None
            b_conf = leaf_res["token_confidence"] or 0.0
            if b_missing and fb_ents and b_conf < conf_threshold:
                print(
                    f"  [Branch {idx} Entity Fallback] conf={b_conf:.3f} < {conf_threshold}, entities={fb_ents}",
                    flush=True,
                )
                fb_ret = await mini_graph_retrieve(
                    rag,
                    sq,
                    base_url,
                    model,
                    api_key,
                    top_k=sub_top_k,
                    override_entities=[str(e) for e in fb_ents],
                    interval=interval,
                )
                retrieval_calls += 1
                fb_leaf = call_chat(
                    base_url,
                    model,
                    api_key,
                    LEAF_EXTRACT_SYSTEM,
                    f"Sub-query:\n{sq}\n\nEntity-Focused Retrieved Graph & Sources:\n{fb_ret['context']}",
                    max_tokens=4096,
                    request_logprobs=True,
                    json_mode=True,
                )
                if interval > 0:
                    time.sleep(interval)
                branch_record["entity_fallback_used"] = True
                branch_record["fallback_entities"] = fb_ents
                branch_record["fallback_result"] = extract_json_block(fb_leaf["content"])
                branch_record["fallback_confidence"] = fb_leaf["token_confidence"]

            branches.append(branch_record)
    else:
        # Undecomposable atomic query -> Entity Node Fine-grained Fallback
        fb_ents = root_leaf_obj.get("fallback_entities") if isinstance(root_leaf_obj, dict) else None
        if fb_ents:
            print(f"  [Root Entity Fallback] undecomposable, entities={fb_ents}", flush=True)
            fb_ret = await mini_graph_retrieve(
                rag,
                question,
                base_url,
                model,
                api_key,
                top_k=sub_top_k,
                override_entities=[str(e) for e in fb_ents],
                interval=interval,
            )
            retrieval_calls += 1
            fb_leaf = call_chat(
                base_url,
                model,
                api_key,
                LEAF_EXTRACT_SYSTEM,
                f"Query:\n{question}\n\nEntity-Focused Retrieved Graph & Sources:\n{fb_ret['context']}",
                max_tokens=4096,
                request_logprobs=True,
                json_mode=True,
            )
            if interval > 0:
                time.sleep(interval)
            branches.append(
                {
                    "branch_id": "B_ENT",
                    "sub_query": question,
                    "entities_from_query": fb_ents,
                    "leaf_confidence": fb_leaf["token_confidence"],
                    "leaf_result": extract_json_block(fb_leaf["content"]),
                    "entity_fallback_used": True,
                }
            )

    # Step 3: Bottom-Up Structured Evidence Backtracing Aggregation (v2.1: isolated branches preferred)
    isolated_branches = []
    for b in branches:
        entry = {
            "branch_id": b["branch_id"],
            "sub_query": b["sub_query"],
            "leaf_confidence": b["leaf_confidence"],
            "leaf_result": b["leaf_result"],
        }
        if b.get("entity_fallback_used") and "fallback_result" in b:
            entry["entity_fallback_result"] = b["fallback_result"]
        isolated_branches.append(entry)

    has_isolated_cards = any(
        isinstance(e.get("leaf_result"), dict) and e["leaf_result"].get("evidence_cards")
        for e in isolated_branches
    )
    if len(isolated_branches) >= 2 and has_isolated_cards:
        backtrace_payload = isolated_branches
    else:
        backtrace_payload = [
            {
                "branch_id": "B0_root",
                "sub_query": question,
                "leaf_confidence": root_conf,
                "leaf_result": root_leaf_obj,
            }
        ] + isolated_branches

    temporal_facts = compute_temporal_facts(backtrace_payload)
    agg_res = call_chat(
        base_url,
        model,
        api_key,
        ROOT_BACKTRACE_SYSTEM,
        (
            f"Original Question:\n{question}\n\n"
            f"Branch Leaf Results (Bottom-Up Backtracing):\n"
            f"{json.dumps(backtrace_payload, ensure_ascii=False, indent=2)}\n\n"
            f"Verified Symbolic Temporal Arithmetic (TRUST THESE EXACT CALCULATIONS):\n"
            f"{json.dumps(temporal_facts, ensure_ascii=False, indent=2)}"
        ),
        max_tokens=4096,
        request_logprobs=True,
    )

    total_ms = round((time.monotonic() - t_start) * 1000, 1)
    return {
        "query_id": qid,
        "method": "prune_mini_depth2",
        "question": question,
        "early_pruned": False,
        "retrieval_calls": retrieval_calls,
        "root_fast_path": {
            "entities_from_query": root_ret["entities_from_query"],
            "root_leaf_confidence": root_conf,
            "root_missing": root_missing,
            "root_leaf_result": root_leaf_obj,
        },
        "decomposition": dec_obj,
        "branches": branches,
        "answer": agg_res["content"],
        "root_token_confidence": agg_res["token_confidence"],
        "has_logprobs": agg_res["has_logprobs"],
        "total_latency_ms": total_ms,
    }


async def main_async(args):
    os.environ["EMBEDDING_PROFILE"] = "bge_m3"
    base_url, model, api_key = load_api_config()
    working_dir = ROOT / "LiHua-World-bge-m3"
    print(f"Loading MiniRAG index from {working_dir} ...", flush=True)
    rag = model_config.create_rag(working_dir)

    qa_data = read_json(ROOT / "dataset/LiHua-World/qa/query_set.json")
    per_query = read_json(ROOT / "experiments/tinybert_answer_validation/runs/v1/per_query_answers.json")
    tiny_baseline = {r["query_id"]: r for r in per_query if r["method"] == "TinyBERT"}
    frozen_contexts = (
        read_json(ROOT / "experiments/tinybert_answer_validation/runs/v1/contexts.json")
        if args.use_frozen_root
        else {}
    )

    if args.qids.strip().lower() == "all":
        qids = sorted(tiny_baseline.keys(), key=int)
    elif args.qids.strip().lower() == "full":
        qids = sorted(qa_data.keys(), key=int)
    else:
        qids = [x.strip() for x in args.qids.split(",") if x.strip()]

    run_dir = OUT_ROOT / args.run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    # Auto-tee stdout & stderr to runs/<run_name>/run.log
    log_path = run_dir / "run.log"
    log_file = log_path.open("a", encoding="utf-8", buffering=1)

    class _Tee:
        def __init__(self, stream, lf):
            self._stream = stream
            self._lf = lf
        def write(self, data):
            self._stream.write(data)
            self._lf.write(data)
            return len(data)
        def flush(self):
            self._stream.flush()
            self._lf.flush()

    sys.stdout = _Tee(sys.stdout, log_file)
    sys.stderr = _Tee(sys.stderr, log_file)
    print(f"\n=== Session started at {time.strftime('%Y-%m-%d %H:%M:%S')} | log={log_path} ===", flush=True)

    summary = []
    for qid in qids:
        out_file = run_dir / f"Q{qid}_prune_mini.json"
        question = qa_data[qid]["question"]
        ref_ans = qa_data[qid]["answer"]
        base_rec = tiny_baseline.get(qid, {})

        if out_file.exists():
            res = read_json(out_file)
            print(
                f"[CACHE] Q{qid} | early_pruned={res.get('early_pruned')} "
                f"| RN={res.get('retrieval_calls')} | conf={res.get('root_token_confidence')}",
                flush=True,
            )
        else:
            print(f"\n[RUN] Q{qid}: {question}", flush=True)
            res = await run_prune_mini_single(
                rag,
                qid,
                question,
                base_url,
                model,
                api_key,
                conf_threshold=args.conf_threshold,
                root_top_k=args.root_top_k,
                sub_top_k=args.sub_top_k,
                interval=args.interval,
                frozen_root_context=frozen_contexts[qid]["context"] if args.use_frozen_root else None,
            )
            res["reference_answer"] = ref_ans
            res["frozen_tinybert_verdict"] = {
                "task_verdict": base_rec.get("task_verdict"),
                "support_verdict": base_rec.get("support_verdict"),
            }
            write_json(out_file, res)
            print(
                f"[DONE] Q{qid} | early_pruned={res['early_pruned']} | RN={res['retrieval_calls']} "
                f"| latency={res['total_latency_ms']}ms | root_conf={res['root_token_confidence']}",
                flush=True,
            )

        summary.append(
            {
                "query_id": qid,
                "question": question,
                "reference_answer": ref_ans,
                "frozen_tinybert_verdict": res.get("frozen_tinybert_verdict"),
                "early_pruned": res.get("early_pruned"),
                "retrieval_calls": res.get("retrieval_calls"),
                "sub_queries": (res.get("decomposition") or {}).get("sub_queries"),
                "entity_fallbacks": [b.get("entity_fallback_used") for b in res.get("branches", [])],
                "answer": res["answer"],
                "root_token_confidence": res["root_token_confidence"],
                "total_latency_ms": res["total_latency_ms"],
            }
        )

    n = len(summary)
    stats = {
        "n": n,
        "early_pruned_count": sum(1 for r in summary if r["early_pruned"]),
        "early_pruned_rate": round(sum(1 for r in summary if r["early_pruned"]) / n, 4) if n else 0,
        "avg_retrieval_calls": round(sum(r["retrieval_calls"] or 0 for r in summary) / n, 2) if n else 0,
        "avg_latency_ms": round(sum(r["total_latency_ms"] or 0 for r in summary) / n, 1) if n else 0,
    }
    write_json(run_dir / "prune_mini_summary.json", {"stats": stats, "records": summary})
    # Also export standard MiniRAG CSV for reproduce/evaluate_results.py
    import csv
    csv_path = run_dir / "minirag_output.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["Question", "Gold Answer", "minirag"])
        w.writeheader()
        for r in summary:
            w.writerow(
                {
                    "Question": r["question"],
                    "Gold Answer": r["reference_answer"],
                    "minirag": (r["answer"] or "").strip(),
                }
            )
    print(f"\nStats: {json.dumps(stats, ensure_ascii=False)}")
    print(f"Saved summary to {run_dir / 'prune_mini_summary.json'} and {csv_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-name", default="prune_mini_v2")
    ap.add_argument("--qids", default="49")
    ap.add_argument("--conf-threshold", type=float, default=0.85)
    ap.add_argument("--root-top-k", type=int, default=20)
    ap.add_argument("--sub-top-k", type=int, default=16)
    ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--use-frozen-root", action="store_true", help="Use frozen TinyBERT context for Root Fast Path")
    args = ap.parse_args()
    asyncio.run(main_async(args))
