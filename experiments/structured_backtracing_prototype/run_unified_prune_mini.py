"""Completely Unified Prune-MiniRAG (v3 Unified) for BOTH MultiHop-RAG and LiHua-World.

100% identical across all datasets:
- Identical bottom retrieval: mini_submodular_edge_coverage=True (alpha_vec=5.0, alpha_edge=2.0, gamma=0.5)
- Identical domain-agnostic prompts (DECOMPOSE / LEAF_EXTRACT / ROOT_BACKTRACE)
- Identical early-pruning gate (conf >= 0.85, no missing_info, distinct_sources_or_timestamps >= 2 for multi-evidence queries)
- Identical hyperparameters (root_top_k=60, sub_top_k=20, max_depth=2)
- Identical Step-3 backtracing: ALWAYS retains B0_root alongside isolated branches (fixes root recall loss on news multi-hop while preserving isolated branch precision on chat logs) + automatic silent temporal arithmetic.
"""

import argparse
import asyncio
from collections import defaultdict
from copy import deepcopy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
import urllib.request
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
MULTIHOP = ROOT / "experiments/native_mini_multihop"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(MULTIHOP))

os.environ["LLM_PROFILE"] = "default"
os.environ["EMBEDDING_PROFILE"] = "bge_m3"

import json_repair
import numpy as np
import torch
from minirag import operate
from minirag.base import QueryParam
from minirag.operate import _build_mini_query_context
from minirag.prompt import PROMPTS
import paired
from run_prototype import (
    call_chat,
    extract_json_block,
    load_api_config,
    read_json,
    write_json,
)

OUT_ROOT = Path(__file__).resolve().parent / "runs"
MH_INDEX = MULTIHOP / "index"
MH_SUBMOD_RET = MULTIHOP / "trace_followup/submodular_coverage/retrieval"
LIHUA_INDEX = ROOT / "LiHua-World-bge-m3"
LIHUA_QSET = ROOT / "dataset/LiHua-World/qa/query_set.json"
LIHUA_PARSING = ROOT / "experiments/full_lihua_acc_20261021/runs/full637_v2/parsing"

# ---------------------------------------------------------------------------
# 100% Domain-Agnostic Unified Prompts (Zero Dataset-Specific Examples)
# ---------------------------------------------------------------------------
UNIFIED_DECOMPOSE_SYSTEM = """You are a query decomposition controller for a multi-hop GraphRAG tree.
The single-turn retrieval attempt had low confidence or missing evidence. Decompose the question into 2 independent, atomic sub-queries targeting the two distinct entities, events, documents, or claims involved so each can be retrieved separately without context interference.

Output STRICT JSON:
{
  "decomposable": true or false,
  "sub_queries": ["atomic sub-query 1", "atomic sub-query 2"],
  "reasoning": "brief reason"
}

STRICT RULES:
1. Whenever the question involves two distinct events, actions, timepoints, documents, or entities to compare or combine (e.g., chronological order, cross-document consistency, comparison, or multi-hop entity bridging), set "decomposable": true and split into 2 self-contained sub-queries.
2. Make each sub-query self-contained with explicit entity names, source/document cues, and ask for exact facts, timestamps/dates, and status/outcomes.
3. Only set "decomposable": false if the question genuinely asks about a single indivisible atomic fact."""

UNIFIED_LEAF_EXTRACT_SYSTEM = """You are a leaf-node evidence extractor for GraphRAG Bottom-Up Backtracing.
Given ONE query and its retrieved Entities + Sources, extract concise structured evidence cards grounded strictly in the retrieved Sources.

Output STRICT JSON:
{
  "sub_query": "the query",
  "leaf_answer": "concise 1-2 sentence direct answer grounded strictly in Sources",
  "evidence_cards": [
    {
      "target_entity": "main entity, person, or organization",
      "claim_or_event": "exact fact, claim, or event witnessed in the source",
      "timestamp_or_source": "exact timestamp/date (e.g. YYYY-MM-DD HH:MM) or document/outlet name if present, else null",
      "status": "confirmed | reported | planned | declined | contrasting | unknown",
      "source_id": "integer source id from Sources table",
      "witness": "very short verbatim quote or exact paraphrase from that source"
    }
  ],
  "missing_info": "null if ALL parts of the query are explicitly witnessed in Sources; otherwise briefly state what event, document, date, or hop is missing",
  "fallback_entities": ["1-2 refined entity/topic keywords for fine-grained retrieval if missing_info is not null"]
}

Strict rules:
- Ground every card strictly in the provided Sources table; never invent facts or rely on outside knowledge.
- Distinguish clearly between confirmed/completed facts, planned/scheduled actions, and denied/declined outcomes.
- If the query requires TWO distinct facts, events, or sources and only ONE is witnessed in Sources, set missing_info to name the missing part."""

UNIFIED_ROOT_BACKTRACE_SYSTEM = """You are the root-node aggregator for Unified Prune-MiniRAG Bottom-Up Backtracing.
You receive the original question, structured evidence cards from the Root retrieval (B0_root) and any isolated sub-query branches (B1, B2), plus optional verified symbolic temporal calculations.

Follow these strict rules:
1. Cross-check evidence cards across B0_root and all isolated branches (B1, B2) to ensure you match the exact target entities, events, sources, and statuses asked by the question.
2. For temporal-order or duration questions, rely directly on the verified timestamps and symbolic temporal calculations (if provided). Do not require a causal link when only chronological order is asked.
3. For multi-source comparison, consistency, or Yes/No questions, verify both sides from the evidence cards before stating your conclusion clearly.
4. Distinguish clearly between confirmed/completed outcomes vs planned/scheduled/alleged claims vs declined outcomes.
5. Only state that there is insufficient information if essential evidence is genuinely absent across ALL provided evidence cards (B0_root and branches); if the evidence cards support a clear answer, state it directly and concisely (1-3 sentences) citing branch/source IDs (e.g., [B0-S2], [B1-S0]).
6. Do NOT invent facts outside the provided evidence cards."""


def ensure_reachable_opener():
    """Bypass dead local Windows system proxy if it refuses connections."""
    proxies = urllib.request.getproxies()
    for pval in proxies.values():
        m = re.search(r"127\.0\.0\.1:(\d+)", str(pval))
        if m:
            port = int(m.group(1))
            try:
                s = socket.create_connection(("127.0.0.1", port), timeout=1.5)
                s.close()
            except OSError:
                print(f"[NET] System proxy 127.0.0.1:{port} is unreachable; installing direct opener.", flush=True)
                urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
            break


def is_missing(val) -> bool:
    if val is None:
        return False
    s = str(val).strip().lower()
    return s not in ("", "null", "none", "n/a", "no")


def needs_multi_evidence(question: str) -> bool:
    q = f" {question.lower()} "
    markers = (
        " both ", " before ", " after ", " compared to ", " in contrast ",
        " consistent", " inconsistent", " differ", " different ",
        " more than ", " less than ", " between ", " earlier ", " later ",
        " how many days ", " how long ", " while ", " also ",
        " respectively", " separate article",
    )
    return any(m in q for m in markers)


def distinct_evidence_units(leaf_obj) -> int:
    if not isinstance(leaf_obj, dict):
        return 0
    cards = leaf_obj.get("evidence_cards") or []
    sids, tss = set(), set()
    for c in cards:
        if not isinstance(c, dict):
            continue
        sid = str(c.get("source_id") or "").strip()
        ts = str(c.get("timestamp_or_source") or "").strip()
        if sid and sid.lower() not in ("null", "none", "unknown"):
            sids.add(sid)
        if ts and ts.lower() not in ("null", "none", "unknown"):
            tss.add(ts)
    return max(len(sids), len(tss))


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


def compute_temporal_facts(payload: list[dict]) -> list[str]:
    events = []
    seen = set()
    for b in payload:
        bid = b.get("branch_id", "B")
        for key in ("leaf_result", "entity_fallback_result"):
            res = b.get(key)
            if not isinstance(res, dict):
                continue
            for idx, c in enumerate(res.get("evidence_cards") or []):
                if not isinstance(c, dict):
                    continue
                raw_ts = c.get("timestamp_or_source")
                dt = parse_card_datetime(raw_ts)
                if dt is None:
                    continue
                ev = str(c.get("claim_or_event") or "")[:90]
                sig = (dt.isoformat(), ev[:40])
                if sig in seen:
                    continue
                seen.add(sig)
                events.append((dt, f"{bid}-C{idx}", raw_ts, ev))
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
                f"[{id1} @ {raw1} ({ev1})] vs [{id2} @ {raw2} ({ev2})]: {id1} is {rel} than {id2}."
            )
    return facts[:20]


def indexed_edge_vote(paths, edges):
    votes_by_edge = defaultdict(list)
    for rank, edge in enumerate(edges):
        pair = edge["src_id"], edge["tgt_id"]
        votes_by_edge[pair].append((rank, pair))
    result = deepcopy(paths)
    relations_by_path = {}
    for anchor in result.values():
        for path, scores in anchor["Path"].items():
            if not scores:
                continue
            hops = set(zip(path, path[1:]))
            votes = sorted(vote for hop in hops for vote in votes_by_edge.get(hop, ()))
            if votes:
                relations_by_path.setdefault(path, []).extend(pair for _, pair in votes)
            scores.append(len(votes))
    return result, relations_by_path


def call_chat_resilient(base_url, model, api_key, sys_p, user_p, *, max_tokens=4096, request_logprobs=False, json_mode=False, max_retries=6):
    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            ensure_reachable_opener()
            return call_chat(
                base_url, model, api_key, sys_p, user_p,
                max_tokens=max_tokens, request_logprobs=request_logprobs, json_mode=json_mode,
            )
        except Exception as exc:
            last_err = exc
            delay = min(60, 10 * attempt)
            print(f"  [API RETRY] attempt={attempt} err={type(exc).__name__}: {exc}; sleep {delay}s", flush=True)
            time.sleep(delay)
    raise RuntimeError(f"call_chat failed after {max_retries} retries: {last_err}")


async def mini_graph_retrieve(
    rag, query: str, base_url: str, model: str, api_key: str, *,
    top_k: int = 20, override_entities: list[str] | None = None,
    override_types: list[str] | None = None, interval: float = 1.5,
):
    type_pool, _ = await rag.chunk_entity_relation_graph.get_types()
    if override_entities is None:
        kw_prompt = PROMPTS["minirag_query2kwd"].format(query=query, TYPE_POOL=type_pool)
        res = call_chat_resilient(
            base_url, model, api_key,
            "You are a precise keyword and entity extractor. Return valid JSON only.",
            kw_prompt, max_tokens=2048, json_mode=True,
        )
        if interval > 0:
            time.sleep(interval)
        kw_data = json_repair.loads(res["content"])
        if not isinstance(kw_data, dict):
            kw_data = {}
        type_keywords = kw_data.get("answer_type_keywords", [])
        entities_from_query = kw_data.get("entities_from_query", [])[:5]
    else:
        type_keywords = override_types or []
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
    with patch.multiple(operate, edge_vote_path=indexed_edge_vote):
        context = await _build_mini_query_context(
            entities_from_query, type_keywords, query,
            rag.chunk_entity_relation_graph, rag.entities_vdb,
            rag.entity_name_vdb, rag.relationships_vdb, rag.chunks_vdb,
            rag.text_chunks, rag.embedding_func, qparam,
        )
    return {"entities_from_query": entities_from_query, "type_keywords": type_keywords, "context": context or ""}


async def run_one_unified(
    rag, qid: str, question: str, base_url: str, model: str, api_key: str, *,
    conf_threshold: float = 0.85, root_top_k: int = 60, sub_top_k: int = 20,
    interval: float = 1.5, precomputed_root_context: str | None = None,
    cached_root_ents: list[str] | None = None, cached_root_types: list[str] | None = None,
):
    t_start = time.monotonic()
    retrieval_calls = 1

    if precomputed_root_context is not None:
        root_ctx = precomputed_root_context
    else:
        root_ret = await mini_graph_retrieve(
            rag, question, base_url, model, api_key,
            top_k=root_top_k, override_entities=cached_root_ents,
            override_types=cached_root_types, interval=interval,
        )
        root_ctx = root_ret["context"]

    # Step 0: Root Fast Path
    root_leaf = call_chat_resilient(
        base_url, model, api_key,
        UNIFIED_LEAF_EXTRACT_SYSTEM,
        f"Query:\n{question}\n\nRetrieved Graph & Sources:\n{root_ctx}",
        max_tokens=4096, request_logprobs=True, json_mode=True,
    )
    root_leaf_obj = extract_json_block(root_leaf["content"])
    if interval > 0:
        time.sleep(interval)

    root_conf = root_leaf["token_confidence"] or 0.0
    root_missing = is_missing(root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else "parse_error")
    has_cards = bool(isinstance(root_leaf_obj, dict) and root_leaf_obj.get("evidence_cards"))
    multi_q = needs_multi_evidence(question)
    n_distinct = distinct_evidence_units(root_leaf_obj)
    cov_ok = (n_distinct >= 2) if multi_q else has_cards

    if root_conf >= conf_threshold and not root_missing and cov_ok:
        print(f"  [EARLY PRUNE] conf={root_conf:.3f}, distinct={n_distinct} (multi={multi_q})", flush=True)
        early_payload = [{"branch_id": "B0_root", "sub_query": question, "leaf_result": root_leaf_obj}]
        tfacts = compute_temporal_facts(early_payload)
        user_msg = (
            f"Original Question:\n{question}\n\n"
            f"Evidence Cards (Root Early-Pruned):\n{json.dumps(early_payload, ensure_ascii=False, indent=2)}"
        )
        if tfacts:
            user_msg += f"\n\nVerified Symbolic Temporal Arithmetic:\n{json.dumps(tfacts, ensure_ascii=False, indent=2)}"
        agg_res = call_chat_resilient(
            base_url, model, api_key, UNIFIED_ROOT_BACKTRACE_SYSTEM, user_msg,
            max_tokens=2048, request_logprobs=True,
        )
        return {
            "query_id": qid, "method": "unified_prune_mini_v3", "question": question,
            "early_pruned": True, "retrieval_calls": retrieval_calls,
            "root_fast_path": {"root_leaf_confidence": root_conf, "root_missing": root_missing, "distinct_units": n_distinct, "root_leaf_result": root_leaf_obj},
            "decomposition": None, "branches": [],
            "answer": agg_res["content"], "root_token_confidence": agg_res["token_confidence"],
            "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
        }

    # Step 1: Adaptive 2-Way Decomposition
    print(f"  [EXPAND] conf={root_conf:.3f}, missing={root_missing}, distinct={n_distinct} -> decomposing", flush=True)
    dec_res = call_chat_resilient(
        base_url, model, api_key, UNIFIED_DECOMPOSE_SYSTEM,
        f"Question:\n{question}\n\nInitial Attempt Missing Info:\n{root_leaf_obj.get('missing_info') if isinstance(root_leaf_obj, dict) else 'low confidence'}",
        max_tokens=2048, json_mode=True,
    )
    dec_obj = extract_json_block(dec_res["content"])
    if interval > 0:
        time.sleep(interval)

    sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
    branches = []

    if isinstance(dec_obj, dict) and dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
        for idx, sq in enumerate(sub_queries[:2], start=1):
            print(f"  [Branch {idx}] {sq[:100]}", flush=True)
            ret = await mini_graph_retrieve(rag, sq, base_url, model, api_key, top_k=sub_top_k, interval=interval)
            retrieval_calls += 1
            leaf_res = call_chat_resilient(
                base_url, model, api_key, UNIFIED_LEAF_EXTRACT_SYSTEM,
                f"Sub-query:\n{sq}\n\nRetrieved Graph & Sources:\n{ret['context']}",
                max_tokens=4096, request_logprobs=True, json_mode=True,
            )
            leaf_obj = extract_json_block(leaf_res["content"])
            if interval > 0:
                time.sleep(interval)

            branch_rec = {
                "branch_id": f"B{idx}", "sub_query": sq,
                "entities_from_query": ret["entities_from_query"],
                "leaf_confidence": leaf_res["token_confidence"],
                "leaf_result": leaf_obj, "entity_fallback_used": False,
            }
            b_missing = is_missing(leaf_obj.get("missing_info") if isinstance(leaf_obj, dict) else None)
            fb_ents = leaf_obj.get("fallback_entities") if isinstance(leaf_obj, dict) else None
            b_conf = leaf_res["token_confidence"] or 0.0
            if b_missing and fb_ents and b_conf < conf_threshold:
                print(f"  [Branch {idx} Fallback] conf={b_conf:.3f}, ents={fb_ents}", flush=True)
                fb_ret = await mini_graph_retrieve(
                    rag, sq, base_url, model, api_key, top_k=sub_top_k,
                    override_entities=[str(e) for e in fb_ents], interval=interval,
                )
                retrieval_calls += 1
                fb_leaf = call_chat_resilient(
                    base_url, model, api_key, UNIFIED_LEAF_EXTRACT_SYSTEM,
                    f"Sub-query:\n{sq}\n\nEntity-Focused Retrieved Graph & Sources:\n{fb_ret['context']}",
                    max_tokens=4096, request_logprobs=True, json_mode=True,
                )
                if interval > 0:
                    time.sleep(interval)
                branch_rec["entity_fallback_used"] = True
                branch_rec["fallback_entities"] = fb_ents
                branch_rec["fallback_result"] = extract_json_block(fb_leaf["content"])
                branch_rec["fallback_confidence"] = fb_leaf["token_confidence"]
            branches.append(branch_rec)
    else:
        fb_ents = root_leaf_obj.get("fallback_entities") if isinstance(root_leaf_obj, dict) else None
        if fb_ents:
            print(f"  [Root Fallback] ents={fb_ents}", flush=True)
            fb_ret = await mini_graph_retrieve(
                rag, question, base_url, model, api_key, top_k=sub_top_k,
                override_entities=[str(e) for e in fb_ents], interval=interval,
            )
            retrieval_calls += 1
            fb_leaf = call_chat_resilient(
                base_url, model, api_key, UNIFIED_LEAF_EXTRACT_SYSTEM,
                f"Query:\n{question}\n\nEntity-Focused Retrieved Graph & Sources:\n{fb_ret['context']}",
                max_tokens=4096, request_logprobs=True, json_mode=True,
            )
            if interval > 0:
                time.sleep(interval)
            branches.append({
                "branch_id": "B_ENT", "sub_query": question, "entities_from_query": fb_ents,
                "leaf_confidence": fb_leaf["token_confidence"],
                "leaf_result": extract_json_block(fb_leaf["content"]), "entity_fallback_used": True,
            })

    # Step 3: ALWAYS retain B0_root alongside isolated branches (Unified Root-Preserving Backtracing)
    payload = [
        {"branch_id": "B0_root", "sub_query": question, "leaf_confidence": root_conf, "leaf_result": root_leaf_obj}
    ]
    for b in branches:
        entry = {
            "branch_id": b["branch_id"], "sub_query": b["sub_query"],
            "leaf_confidence": b["leaf_confidence"], "leaf_result": b["leaf_result"],
        }
        if b.get("entity_fallback_used") and "fallback_result" in b:
            entry["entity_fallback_result"] = b["fallback_result"]
        payload.append(entry)

    tfacts = compute_temporal_facts(payload)
    user_msg = (
        f"Original Question:\n{question}\n\n"
        f"Evidence Cards (B0_root + Isolated Branches):\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )
    if tfacts:
        user_msg += f"\n\nVerified Symbolic Temporal Arithmetic:\n{json.dumps(tfacts, ensure_ascii=False, indent=2)}"

    agg_res = call_chat_resilient(
        base_url, model, api_key, UNIFIED_ROOT_BACKTRACE_SYSTEM, user_msg,
        max_tokens=2048, request_logprobs=True,
    )
    return {
        "query_id": qid, "method": "unified_prune_mini_v3", "question": question,
        "early_pruned": False, "retrieval_calls": retrieval_calls,
        "root_fast_path": {"root_leaf_confidence": root_conf, "root_missing": root_missing, "distinct_units": n_distinct, "root_leaf_result": root_leaf_obj},
        "decomposition": dec_obj, "branches": branches,
        "answer": agg_res["content"], "root_token_confidence": agg_res["token_confidence"],
        "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
    }


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=("multihop", "lihua"), required=True)
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--conf-threshold", type=float, default=0.85)
    ap.add_argument("--root-top-k", type=int, default=60)
    ap.add_argument("--sub-top-k", type=int, default=20)
    ap.add_argument("--interval", type=float, default=1.5)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    ensure_reachable_opener()
    torch.set_num_threads(4)
    base_url, model, api_key = load_api_config()
    out_dir = OUT_ROOT / args.run_name
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.dataset == "multihop":
        index_dir = MH_INDEX
        raw_q = paired.verify_dev("dev_queries.json")
        gold_map = {str(q["qid"]): q for q in paired.verify_dev("dev_evaluation.json")}
        items = [
            {
                "qid": str(q["qid"]), "question": q["question"],
                "reference_answer": gold_map[str(q["qid"])]["answer"],
                "qtype": gold_map[str(q["qid"])].get("question_type", "unknown"),
            }
            for q in raw_q
        ]
    else:
        index_dir = LIHUA_INDEX
        qset = read_json(LIHUA_QSET)
        items = [
            {
                "qid": qid, "question": qset[qid]["question"],
                "reference_answer": qset[qid]["answer"],
                "qtype": qset[qid].get("type", "unknown"),
            }
            for qid in sorted(qset.keys(), key=int)
        ]

    if args.limit > 0:
        items = items[: args.limit]

    with patch("minirag.minirag.set_logger"):
        rag = paired.create_rag(index_dir)

    orig_embed = rag.embedding_func.func
    emb_cache = {}

    async def cached_embed(texts):
        missing = [t for t in texts if t not in emb_cache]
        if missing:
            vecs = await orig_embed(missing)
            for t, v in zip(missing, vecs):
                emb_cache[t] = v
        return np.stack([emb_cache[t] for t in texts])

    for store in (rag.entity_name_vdb, rag.relationships_vdb, rag.chunks_vdb):
        store.embedding_func = cached_embed

    graph = rag.chunk_entity_relation_graph
    orig_hops = graph.get_neighbors_within_k_hops
    hop_cache = {}

    async def cached_hops(entity, hops):
        key = (entity, hops)
        if key not in hop_cache:
            hop_cache[key] = await orig_hops(entity, hops)
        return hop_cache[key]

    graph.get_neighbors_within_k_hops = cached_hops

    records = []
    for idx, item in enumerate(items, 1):
        qid = item["qid"]
        qfile = out_dir / f"Q{qid}_prune_mini.json"
        if qfile.exists():
            records.append(read_json(qfile))
            continue

        pre_ctx = None
        c_ents = c_types = None
        if args.dataset == "multihop":
            pre_ctx = read_json(MH_SUBMOD_RET / f"{qid}.json")["intervention"].get("context") or ""
        else:
            pfile = LIHUA_PARSING / f"{qid}.json"
            if pfile.exists():
                pd = read_json(pfile)
                c_ents = pd.get("entities_from_query") or None
                c_types = pd.get("answer_type_keywords") or None

        print(f"\n[{args.dataset} {idx}/{len(items)}] Q{qid} ({item['qtype']}): {item['question'][:85]}...", flush=True)
        rec = await run_one_unified(
            rag, qid, item["question"], base_url, model, api_key,
            conf_threshold=args.conf_threshold,
            root_top_k=args.root_top_k,
            sub_top_k=args.sub_top_k,
            interval=args.interval,
            precomputed_root_context=pre_ctx,
            cached_root_ents=c_ents,
            cached_root_types=c_types,
        )
        rec["reference_answer"] = item["reference_answer"]
        rec["type"] = item["qtype"]
        write_json(qfile, rec)
        records.append(rec)
        print(
            f"[DONE] Q{qid} | early_pruned={rec['early_pruned']} | RN={rec['retrieval_calls']} "
            f"| lat={rec['total_latency_ms']}ms | conf={rec['root_token_confidence']}",
            flush=True,
        )

    n = len(records)
    pruned = sum(1 for r in records if r.get("early_pruned"))
    stats = {
        "dataset": args.dataset, "n": n,
        "early_pruned_count": pruned,
        "early_pruned_rate": round(pruned / n, 4) if n else 0.0,
        "avg_retrieval_calls": round(sum(r.get("retrieval_calls", 0) for r in records) / n, 2) if n else 0.0,
        "avg_latency_ms": round(sum(r.get("total_latency_ms", 0) for r in records) / n, 1) if n else 0.0,
    }
    write_json(out_dir / "prune_mini_summary.json", {"stats": stats, "records": records})
    print(f"\n=== UNIFIED PRUNE-MINIRAG STATS ({args.dataset}) ===", flush=True)
    print(json.dumps(stats, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
