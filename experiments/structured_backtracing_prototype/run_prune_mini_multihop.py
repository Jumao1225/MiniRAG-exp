"""Domain-general Prune-MiniRAG v2.1 on MultiHop-RAG (405 frozen dev queries).

Combines:
- Bottom layer: MiniRAG heterogeneous graph retrieval with mini_submodular_edge_coverage=True
  (Step 0 Root Fast Path reuses the sealed submodular_coverage context for exact ablation).
- Top layer: Confidence-Guided Early Pruning Gate + 2-Way Physically Isolated Decomposition
  + Entity Node Fallback + Bottom-Up Structured Evidence Backtracing.
- Domain-agnostic prompts & multi-source coverage gate (no LiHua/chat hardcoding).
"""

import argparse
import asyncio
from collections import Counter, defaultdict
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import time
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
from minirag.base import QueryParam
from minirag import operate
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
from run_prune_mini import compute_temporal_facts, is_missing

OUT_ROOT = Path(__file__).resolve().parent / "runs"
SUBMOD_RET = MULTIHOP / "trace_followup/submodular_coverage/retrieval"
MH_INDEX = MULTIHOP / "index"

DECOMPOSE_SYSTEM = """You are a query decomposition controller for a multi-hop GraphRAG tree (Prune-MiniRAG).
The single-turn retrieval attempt had low confidence or missing evidence. Decompose the question into 2 independent, atomic sub-queries targeting the distinct articles, claims, entities, or events involved so each can be retrieved separately without context interference.

Output STRICT JSON:
{
  "decomposable": true or false,
  "sub_queries": ["atomic sub-query 1", "atomic sub-query 2"],
  "reasoning": "brief reason"
}

STRICT RULES:
1. For cross-article comparison, consistency, or multi-hop questions (e.g., "according to both Source A and Source B", "Does Article X differ from Article Y", "before/after"), ALWAYS set "decomposable": true and split into 2 self-contained sub-queries—one per source/claim/hop.
2. Make each sub-query self-contained with explicit entity names, news outlets, or event descriptors.
3. Only set "decomposable": false if the question genuinely asks about a single indivisible atomic fact."""

LEAF_EXTRACT_SYSTEM = """You are a leaf-node evidence extractor for GraphRAG Bottom-Up Backtracing.
Given ONE focused query and its retrieved Entities + Sources, extract concise structured evidence cards that directly address the query.

Output STRICT JSON:
{
  "sub_query": "the query",
  "leaf_answer": "concise 1-2 sentence direct answer grounded strictly in Sources",
  "evidence_cards": [
    {
      "target_entity": "main entity, person, or organization",
      "claim_or_event": "exact fact, claim, or event reported in the source",
      "source_outlet_or_time": "news outlet / publication date / timestamp if present, else null",
      "stance_or_status": "confirmed | reported | alleged | denied | planned | contrasting | unknown",
      "source_id": "integer source id from Sources table",
      "witness": "very short verbatim quote or exact paraphrase from that source"
    }
  ],
  "missing_info": "null if ALL parts of the query are explicitly witnessed in Sources; otherwise briefly state what article/claim/entity/hop is missing",
  "fallback_entities": ["1-2 refined entity/outlet/topic keywords for fine-grained retrieval if missing_info is not null"]
}

Strict rules:
- Ground every card strictly in the provided Sources table; never rely on outside knowledge.
- If the query mentions TWO sources, claims, or hops (e.g., Source A and Source B) and only ONE is witnessed in Sources, you MUST set missing_info to name the missing part."""

ROOT_BACKTRACE_SYSTEM = """You are the root-node aggregator for Graph-Grounded Prune-MiniRAG Bottom-Up Backtracing.
You receive the original question and the structured leaf results (answers + evidence cards) from each independently retrieved branch.

Follow these strict rules:
1. Verify that each branch's evidence cards match the exact entity, outlet/article, and claim asked by the original question.
2. For comparison, consistency, or Yes/No questions across multiple articles, explicitly verify both sides from Branch 1 and Branch 2 before stating Yes/No.
3. If essential evidence is genuinely missing from all branches (or the question is unanswerable from the retrieved corpus), explicitly state that there is insufficient information rather than guessing.
4. For temporal-order questions, use the verified timestamps/dates from the evidence cards.
5. Write a concise, direct final answer (1-3 sentences) grounded ONLY in the branch evidence cards, citing branch/source IDs (e.g., [B1-S0], [B2-S3]).
6. Do NOT invent facts outside the branch evidence cards."""


def needs_multi_evidence_coverage(question: str) -> bool:
    q = f" {question.lower()} "
    markers = (
        " both ", " compared to ", " in contrast ", " consistent", " inconsistent",
        " differ", " different ", " while ", " also ", " before ", " after ",
        " between ", " respectively", " separate article",
    )
    return any(m in q for m in markers)


def distinct_evidence_sources(leaf_obj) -> int:
    if not isinstance(leaf_obj, dict):
        return 0
    cards = leaf_obj.get("evidence_cards") or []
    keys = set()
    for c in cards:
        if not isinstance(c, dict):
            continue
        sid = str(c.get("source_id") or "").strip()
        outlet = str(c.get("source_outlet_or_time") or "").strip()
        if sid and sid.lower() not in ("null", "none", "unknown"):
            keys.add(("sid", sid))
        elif outlet and outlet.lower() not in ("null", "none", "unknown"):
            keys.add(("out", outlet))
    return len(keys)


def call_chat_resilient(base_url, model, api_key, sys_p, user_p, *, max_tokens=4096, request_logprobs=False, json_mode=False, max_retries=5):
    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            return call_chat(
                base_url, model, api_key, sys_p, user_p,
                max_tokens=max_tokens, request_logprobs=request_logprobs, json_mode=json_mode,
            )
        except Exception as exc:
            last_err = exc
            delay = min(60, 15 * attempt)
            print(f"  [API RETRY] attempt={attempt} err={type(exc).__name__}: {exc}; sleep {delay}s", flush=True)
            time.sleep(delay)
    raise RuntimeError(f"call_chat failed after {max_retries} retries: {last_err}")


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


async def mini_graph_retrieve(
    rag,
    query: str,
    base_url: str,
    model: str,
    api_key: str,
    *,
    top_k: int = 20,
    override_entities: list[str] | None = None,
    interval: float = 2.0,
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
    with patch.multiple(operate, edge_vote_path=indexed_edge_vote):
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


async def run_one(
    rag,
    qid: str,
    question: str,
    base_url: str,
    model: str,
    api_key: str,
    *,
    conf_threshold: float = 0.85,
    sub_top_k: int = 20,
    interval: float = 2.0,
    frozen_root_context: str,
):
    t_start = time.monotonic()
    retrieval_calls = 1

    # Step 0: Root Fast Path using sealed mini_submodular_edge_coverage context
    root_leaf = call_chat_resilient(
        base_url, model, api_key,
        LEAF_EXTRACT_SYSTEM,
        f"Query:\n{question}\n\nRetrieved Graph & Sources:\n{frozen_root_context}",
        max_tokens=4096, request_logprobs=True, json_mode=True,
    )
    root_leaf_obj = extract_json_block(root_leaf["content"])
    if interval > 0:
        time.sleep(interval)

    root_conf = root_leaf["token_confidence"] or 0.0
    root_missing = is_missing(root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else "parse_error")
    has_cards = bool(isinstance(root_leaf_obj, dict) and root_leaf_obj.get("evidence_cards"))
    multi_q = needs_multi_evidence_coverage(question)
    n_distinct_src = distinct_evidence_sources(root_leaf_obj)
    cov_ok = (n_distinct_src >= 2) if multi_q else has_cards

    if root_conf >= conf_threshold and not root_missing and cov_ok:
        print(f"  [EARLY PRUNE] conf={root_conf:.3f}, distinct_src={n_distinct_src} (multi={multi_q})", flush=True)
        early_payload = [{"branch_id": "B0", "sub_query": question, "leaf_result": root_leaf_obj}]
        agg_res = call_chat_resilient(
            base_url, model, api_key,
            ROOT_BACKTRACE_SYSTEM,
            f"Original Question:\n{question}\n\nBranch Leaf Results (Root Early-Pruned):\n{json.dumps(early_payload, ensure_ascii=False, indent=2)}",
            max_tokens=2048, request_logprobs=True,
        )
        return {
            "query_id": qid,
            "method": "prune_mini_multihop_v21",
            "question": question,
            "early_pruned": True,
            "retrieval_calls": retrieval_calls,
            "root_fast_path": {
                "root_leaf_confidence": root_conf,
                "root_missing": root_missing,
                "distinct_sources": n_distinct_src,
                "root_leaf_result": root_leaf_obj,
            },
            "decomposition": None,
            "branches": [],
            "answer": agg_res["content"],
            "root_token_confidence": agg_res["token_confidence"],
            "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
        }

    # Step 1: Adaptive 2-Way Decomposition
    print(f"  [EXPAND] conf={root_conf:.3f}, missing={root_missing}, distinct_src={n_distinct_src} -> decomposing", flush=True)
    dec_res = call_chat_resilient(
        base_url, model, api_key,
        DECOMPOSE_SYSTEM,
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
            ret = await mini_graph_retrieve(
                rag, sq, base_url, model, api_key, top_k=sub_top_k, interval=interval
            )
            retrieval_calls += 1
            leaf_res = call_chat_resilient(
                base_url, model, api_key,
                LEAF_EXTRACT_SYSTEM,
                f"Sub-query:\n{sq}\n\nRetrieved Graph & Sources:\n{ret['context']}",
                max_tokens=4096, request_logprobs=True, json_mode=True,
            )
            leaf_obj = extract_json_block(leaf_res["content"])
            if interval > 0:
                time.sleep(interval)

            branch_rec = {
                "branch_id": f"B{idx}",
                "sub_query": sq,
                "entities_from_query": ret["entities_from_query"],
                "leaf_confidence": leaf_res["token_confidence"],
                "leaf_result": leaf_obj,
                "entity_fallback_used": False,
            }
            b_missing = is_missing(leaf_obj.get("missing_info") if isinstance(leaf_obj, dict) else None)
            fb_ents = leaf_obj.get("fallback_entities") if isinstance(leaf_obj, dict) else None
            b_conf = leaf_res["token_confidence"] or 0.0
            if b_missing and fb_ents and b_conf < conf_threshold:
                print(f"  [Branch {idx} Fallback] conf={b_conf:.3f}, ents={fb_ents}", flush=True)
                fb_ret = await mini_graph_retrieve(
                    rag, sq, base_url, model, api_key,
                    top_k=sub_top_k, override_entities=[str(e) for e in fb_ents], interval=interval,
                )
                retrieval_calls += 1
                fb_leaf = call_chat_resilient(
                    base_url, model, api_key,
                    LEAF_EXTRACT_SYSTEM,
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
                rag, question, base_url, model, api_key,
                top_k=sub_top_k, override_entities=[str(e) for e in fb_ents], interval=interval,
            )
            retrieval_calls += 1
            fb_leaf = call_chat_resilient(
                base_url, model, api_key,
                LEAF_EXTRACT_SYSTEM,
                f"Query:\n{question}\n\nEntity-Focused Retrieved Graph & Sources:\n{fb_ret['context']}",
                max_tokens=4096, request_logprobs=True, json_mode=True,
            )
            if interval > 0:
                time.sleep(interval)
            branches.append({
                "branch_id": "B_ENT",
                "sub_query": question,
                "entities_from_query": fb_ents,
                "leaf_confidence": fb_leaf["token_confidence"],
                "leaf_result": extract_json_block(fb_leaf["content"]),
                "entity_fallback_used": True,
            })

    # Step 3: Bottom-Up Structured Evidence Backtracing
    isolated = []
    for b in branches:
        entry = {
            "branch_id": b["branch_id"],
            "sub_query": b["sub_query"],
            "leaf_confidence": b["leaf_confidence"],
            "leaf_result": b["leaf_result"],
        }
        if b.get("entity_fallback_used") and "fallback_result" in b:
            entry["entity_fallback_result"] = b["fallback_result"]
        isolated.append(entry)

    has_iso_cards = any(
        isinstance(e.get("leaf_result"), dict) and e["leaf_result"].get("evidence_cards")
        for e in isolated
    )
    if len(isolated) >= 2 and has_iso_cards:
        payload = isolated
    else:
        payload = [{"branch_id": "B0_root", "sub_query": question, "leaf_confidence": root_conf, "leaf_result": root_leaf_obj}] + isolated

    agg_res = call_chat_resilient(
        base_url, model, api_key,
        ROOT_BACKTRACE_SYSTEM,
        f"Original Question:\n{question}\n\nBranch Leaf Results:\n{json.dumps(payload, ensure_ascii=False, indent=2)}",
        max_tokens=2048, request_logprobs=True,
    )
    return {
        "query_id": qid,
        "method": "prune_mini_multihop_v21",
        "question": question,
        "early_pruned": False,
        "retrieval_calls": retrieval_calls,
        "root_fast_path": {
            "root_leaf_confidence": root_conf,
            "root_missing": root_missing,
            "distinct_sources": n_distinct_src,
            "root_leaf_result": root_leaf_obj,
        },
        "decomposition": dec_obj,
        "branches": branches,
        "answer": agg_res["content"],
        "root_token_confidence": agg_res["token_confidence"],
        "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
    }


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-name", default="multihop405_prune_mini_v21")
    ap.add_argument("--conf-threshold", type=float, default=0.85)
    ap.add_argument("--sub-top-k", type=int, default=20)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--limit", type=int, default=0, help="0 means all 405 queries")
    args = ap.parse_args()

    torch.set_num_threads(4)
    queries = paired.verify_dev("dev_queries.json")
    gold_map = {str(q["qid"]): q for q in paired.verify_dev("dev_evaluation.json")}
    if args.limit > 0:
        queries = queries[: args.limit]

    out_dir = OUT_ROOT / args.run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    base_url, model, api_key = load_api_config()

    with patch("minirag.minirag.set_logger"):
        rag = paired.create_rag(MH_INDEX)

    # In-memory embedding and graph-hop caches for fast branch retrieval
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
    for idx, q in enumerate(queries, 1):
        qid = str(q["qid"])
        qfile = out_dir / f"Q{qid}_prune_mini.json"
        if qfile.exists():
            rec = read_json(qfile)
            records.append(rec)
            continue

        ret_row = read_json(SUBMOD_RET / f"{qid}.json")["intervention"]
        root_ctx = ret_row.get("context") or ""
        print(f"\n[{idx}/{len(queries)}] Q{qid}: {q['question'][:90]}...", flush=True)
        rec = await run_one(
            rag, qid, q["question"], base_url, model, api_key,
            conf_threshold=args.conf_threshold,
            sub_top_k=args.sub_top_k,
            interval=args.interval,
            frozen_root_context=root_ctx,
        )
        rec["reference_answer"] = gold_map[qid]["answer"]
        rec["question_type"] = gold_map[qid].get("question_type", "unknown")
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
        "n": n,
        "early_pruned_count": pruned,
        "early_pruned_rate": round(pruned / n, 4) if n else 0.0,
        "avg_retrieval_calls": round(sum(r.get("retrieval_calls", 0) for r in records) / n, 2) if n else 0.0,
        "avg_latency_ms": round(sum(r.get("total_latency_ms", 0) for r in records) / n, 1) if n else 0.0,
    }
    write_json(out_dir / "prune_mini_summary.json", {"stats": stats, "records": records})
    print("\n=== MULTIHOP-RAG PRUNE-MINIRAG STATS ===", flush=True)
    print(json.dumps(stats, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
