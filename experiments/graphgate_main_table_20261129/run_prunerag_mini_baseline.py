"""Direct Baseline: Faithful PruneRAG-on-MiniRAG (Confidence-Guided 2-Way Pruning + Plain-Text Summary Backtracing).

Strict isolation & fair apples-to-apples comparison against Native MiniRAG and GraphGate-RAG v4:
- Uses Native MiniRAG graph retrieval (submodular=False, top_k=60 root / 20 sub).
- Implements PruneRAG's 4 core mechanisms faithfully:
  1. Token-level confidence scoring (PruneRAG Eq. 4) via logprobs.
  2. Confidence-only 2-way early pruning (conf >= tau_A -> accept root answer & stop).
  3. Adaptive query decomposition (max_depth=2) + fine-grained entity-anchor fallback when low confidence.
  4. Bottom-up plain-text summary backtracing (NO structured witness cards, NO 3-way abstain gate,
     NO submodular edge coverage, NO symbolic temporal arithmetic).
"""

import argparse
import asyncio
import csv
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
LARGE_EXP = ROOT / "experiments/large_graph_small_infer_20261127"
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(LARGE_EXP))
sys.path.insert(0, str(PROTO_DIR))

os.environ["LLM_PROFILE"] = "qwen"

from model_config import create_rag
from run_experiment import (
    LIHUA_INDEX,
    LIHUA_QSET,
    call_qwen_chat_async,
    load_qwen_config,
    qwen_retrieve,
)
from run_prototype import extract_json_block, read_json, write_json

SMALL_INDEX = ROOT / "LiHua-World-qwen3b-minilm"

# ---------------------------------------------------------------------------
# PruneRAG-Style Prompts (Plain-Text Summary & Confidence-Guided Tree)
# ---------------------------------------------------------------------------
PRUNERAG_NODE_ANSWER_SYSTEM = """You are a retrieval-augmented question-answering assistant.
Given a query and the retrieved context, provide a concise, direct answer (1-3 sentences) grounded ONLY in the retrieved context.
If the context is insufficient, state clearly what is missing."""

PRUNERAG_LEAF_SUMMARY_SYSTEM = """You are an evidence summarization assistant for bottom-up backtracing.
Given a query and the retrieved context, write a concise plain-text summary (2-4 sentences) of all facts from the context relevant to the query, including names, dates/timestamps, and source IDs when present.
Do not invent facts outside the context."""

PRUNERAG_DECOMPOSE_SYSTEM = """You are a query decomposition controller for a multi-hop RAG tree.
The initial retrieval answer had low confidence. Decide whether the question can be decomposed into 2 simpler atomic sub-queries, or if it cannot be further decomposed and should instead use fine-grained entity-level retrieval.

Output STRICT JSON:
{
  "decomposable": true or false,
  "sub_queries": ["sub-query 1", "sub-query 2"],
  "entity_anchors": ["entity 1", "entity 2"]
}"""

PRUNERAG_ENTITY_ANCHOR_SYSTEM = """Extract 1-3 specific entity names or concrete noun phrases from the query for fine-grained entity-level retrieval.
Output STRICT JSON:
{
  "entity_anchors": ["entity 1", "entity 2"]
}"""

PRUNERAG_BACKTRACE_AGG_SYSTEM = """You are the root aggregator for bottom-up backtracing.
Given the original question and the plain-text evidence summaries collected from the sub-query leaf nodes, synthesize a concise, direct final answer (1-3 sentences) grounded strictly in the provided summaries.
Do not invent facts outside the summaries."""


def cap_context_for_slm(ctx: str, max_chars: int = 24000) -> str:
    """Keep top-ranked Entities and Sources within SLM's 32k context window."""
    if not ctx or len(ctx) <= max_chars:
        return ctx or ""
    if "-----Sources-----" in ctx:
        head, sources = ctx.split("-----Sources-----", 1)
        head_budget = min(len(head), max_chars // 3)
        src_budget = max_chars - head_budget - 32
        return head[:head_budget] + "\n-----Sources-----" + sources[:src_budget]
    return ctx[:max_chars]


def setup_rag_for_index(index_kind: str):
    if index_kind == "small":
        os.environ["EMBEDDING_PROFILE"] = "minilm"
        index_dir = SMALL_INDEX
    else:
        os.environ["EMBEDDING_PROFILE"] = "bge_m3"
        index_dir = LIHUA_INDEX

    torch.set_num_threads(4)
    with patch("minirag.minirag.set_logger"):
        rag = create_rag(str(index_dir))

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
    return rag, index_dir


async def run_one_prunerag_mini(
    rag,
    qid: str,
    question: str,
    base_url: str,
    model: str,
    api_key: str,
    *,
    conf_threshold: float = 0.85,
    root_top_k: int = 60,
    sub_top_k: int = 20,
    interval: float = 0.0,
):
    t_start = time.monotonic()
    retrieval_calls = 1
    llm_calls = 0

    # Step 0: Root retrieval (Native MiniRAG, submodular=False) + candidate answer with Eq.(4) confidence
    root_ret = await qwen_retrieve(
        rag, question, base_url, model, api_key, top_k=root_top_k, submodular=False, interval=interval
    )
    llm_calls += 1  # query2kwd inside qwen_retrieve
    root_ctx = cap_context_for_slm(root_ret["context"])

    root_ans_res = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        PRUNERAG_NODE_ANSWER_SYSTEM,
        f"Question:\n{question}\n\nRetrieved Context:\n{root_ctx}",
        max_tokens=512,
        request_logprobs=True,
    )
    llm_calls += 1
    if interval > 0:
        await asyncio.sleep(interval)

    root_conf = root_ans_res["token_confidence"] if root_ans_res["token_confidence"] is not None else 0.0

    # PruneRAG Confidence-Guided 2-Way Pruning: conf >= tau_A -> Early Prune & Return
    if root_conf >= conf_threshold:
        return {
            "query_id": qid,
            "method": "prunerag_mini_baseline",
            "question": question,
            "early_pruned": True,
            "gate_action": "CONF_PRUNE",
            "retrieval_calls": retrieval_calls,
            "llm_calls": llm_calls,
            "root_entities": root_ret["entities_from_query"],
            "root_fast_path": {
                "root_confidence": root_conf,
                "root_answer": root_ans_res["content"],
                "root_leaf_result": {"plain_summary": root_ans_res["content"]},
            },
            "decomposition": None,
            "branches": [],
            "answer": root_ans_res["content"],
            "root_token_confidence": root_conf,
            "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
        }

    # Step 1: Adaptive Query Decomposition (conf < tau_A)
    dec_res = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        PRUNERAG_DECOMPOSE_SYSTEM,
        f"Question:\n{question}\n\nInitial Low-Confidence Answer:\n{root_ans_res['content']}",
        max_tokens=512,
    )
    llm_calls += 1
    dec_obj = extract_json_block(dec_res["content"])
    if interval > 0:
        await asyncio.sleep(interval)

    sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
    branches = []

    if isinstance(dec_obj, dict) and dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
        for idx, sq in enumerate(sub_queries[:2], start=1):
            sq = str(sq).strip()
            ret = await qwen_retrieve(
                rag, sq, base_url, model, api_key, top_k=sub_top_k, submodular=False, interval=interval
            )
            retrieval_calls += 1
            llm_calls += 1

            leaf_res = await call_qwen_chat_async(
                base_url,
                model,
                api_key,
                PRUNERAG_LEAF_SUMMARY_SYSTEM,
                f"Sub-query:\n{sq}\n\nRetrieved Context:\n{cap_context_for_slm(ret['context'], 18000)}",
                max_tokens=512,
                request_logprobs=True,
            )
            llm_calls += 1
            if interval > 0:
                await asyncio.sleep(interval)

            leaf_conf = leaf_res["token_confidence"] if leaf_res["token_confidence"] is not None else 0.0
            branch_rec = {
                "branch_id": f"B{idx}",
                "sub_query": sq,
                "entities_from_query": ret["entities_from_query"],
                "leaf_confidence": leaf_conf,
                "leaf_result": {"plain_summary": leaf_res["content"]},
                "entity_fallback_used": False,
            }

            # PruneRAG Fine-Grained Entity-Anchor Retrieval if leaf confidence < tau_A
            if leaf_conf < conf_threshold:
                ent_res = await call_qwen_chat_async(
                    base_url,
                    model,
                    api_key,
                    PRUNERAG_ENTITY_ANCHOR_SYSTEM,
                    f"Sub-query:\n{sq}",
                    max_tokens=256,
                )
                llm_calls += 1
                ent_obj = extract_json_block(ent_res["content"])
                anchors = ent_obj.get("entity_anchors") if isinstance(ent_obj, dict) else None
                if isinstance(anchors, list) and anchors:
                    fb_ret = await qwen_retrieve(
                        rag,
                        sq,
                        base_url,
                        model,
                        api_key,
                        top_k=sub_top_k,
                        submodular=False,
                        override_entities=[str(e) for e in anchors[:3]],
                        interval=interval,
                    )
                    retrieval_calls += 1
                    fb_sum = await call_qwen_chat_async(
                        base_url,
                        model,
                        api_key,
                        PRUNERAG_LEAF_SUMMARY_SYSTEM,
                        f"Sub-query:\n{sq}\n\nEntity-Focused Context:\n{cap_context_for_slm(fb_ret['context'], 18000)}",
                        max_tokens=512,
                        request_logprobs=True,
                    )
                    llm_calls += 1
                    if interval > 0:
                        await asyncio.sleep(interval)
                    branch_rec["entity_fallback_used"] = True
                    branch_rec["fallback_entities"] = anchors[:3]
                    branch_rec["fallback_result"] = {"plain_summary": fb_sum["content"]}
                    branch_rec["fallback_confidence"] = fb_sum["token_confidence"]
            branches.append(branch_rec)
    else:
        # Non-decomposable: convert node into fine-grained entity retrieval leaf
        anchors = dec_obj.get("entity_anchors") if isinstance(dec_obj, dict) else None
        if not (isinstance(anchors, list) and anchors):
            anchors = root_ret["entities_from_query"]
        if anchors:
            fb_ret = await qwen_retrieve(
                rag,
                question,
                base_url,
                model,
                api_key,
                top_k=sub_top_k,
                submodular=False,
                override_entities=[str(e) for e in anchors[:3]],
                interval=interval,
            )
            retrieval_calls += 1
            fb_sum = await call_qwen_chat_async(
                base_url,
                model,
                api_key,
                PRUNERAG_LEAF_SUMMARY_SYSTEM,
                f"Query:\n{question}\n\nEntity-Focused Context:\n{cap_context_for_slm(fb_ret['context'], 18000)}",
                max_tokens=512,
                request_logprobs=True,
            )
            llm_calls += 1
            if interval > 0:
                await asyncio.sleep(interval)
            branches.append(
                {
                    "branch_id": "B_ENT",
                    "sub_query": question,
                    "entities_from_query": anchors[:3],
                    "leaf_confidence": fb_sum["token_confidence"],
                    "leaf_result": {"plain_summary": fb_sum["content"]},
                    "entity_fallback_used": True,
                }
            )

    # Step 2: Bottom-Up Plain-Text Summary Backtracing (PruneRAG style: aggregate leaf summaries)
    summary_blocks = []
    for b in branches:
        txt = b["leaf_result"]["plain_summary"]
        if b.get("entity_fallback_used") and "fallback_result" in b:
            txt += "\n[Entity-Level Evidence] " + b["fallback_result"]["plain_summary"]
        summary_blocks.append(f"[{b['branch_id']}] Sub-query: {b['sub_query']}\nSummary: {txt}")

    if not summary_blocks:
        summary_blocks.append(f"[Root] Summary: {root_ans_res['content']}")

    agg_res = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        PRUNERAG_BACKTRACE_AGG_SYSTEM,
        f"Original Question:\n{question}\n\nLeaf Summaries:\n" + "\n\n".join(summary_blocks),
        max_tokens=512,
        request_logprobs=True,
    )
    llm_calls += 1
    if interval > 0:
        await asyncio.sleep(interval)

    return {
        "query_id": qid,
        "method": "prunerag_mini_baseline",
        "question": question,
        "early_pruned": False,
        "gate_action": "CONF_EXPAND",
        "retrieval_calls": retrieval_calls,
        "llm_calls": llm_calls,
        "root_entities": root_ret["entities_from_query"],
        "root_fast_path": {
            "root_confidence": root_conf,
            "root_answer": root_ans_res["content"],
            "root_leaf_result": {"plain_summary": root_ans_res["content"]},
        },
        "decomposition": dec_obj,
        "branches": branches,
        "answer": agg_res["content"],
        "root_token_confidence": agg_res["token_confidence"],
        "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
    }


def export_csv(out_dir: Path, qids: list[str], qset: dict, csv_path: Path):
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Question", "Gold Answer", "minirag"])
        for qid in qids:
            rec = read_json(out_dir / f"Q{qid}.json")
            ans = (rec.get("answer") or "").replace("\n", " ").replace("\r", " ").strip()
            w.writerow([qset[qid]["question"], qset[qid]["answer"], ans])
    print(f"Exported {csv_path} ({len(qids)} rows)", flush=True)


async def main():
    ap = argparse.ArgumentParser(description="PruneRAG-on-MiniRAG Direct Baseline")
    ap.add_argument("--index", choices=("large", "small"), default="large")
    ap.add_argument("--out-subdir", default="prunerag_mini_large")
    ap.add_argument("--conf-threshold", type=float, default=0.85)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--interval", type=float, default=0.0)
    ap.add_argument("--qids", default="", help="Comma-separated qids; empty = all 637")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    base_url, model, api_key = load_qwen_config()
    qset = read_json(LIHUA_QSET)
    if args.qids.strip():
        qids = [x.strip() for x in args.qids.split(",") if x.strip()]
    else:
        qids = sorted(qset.keys(), key=int)
    if args.limit > 0:
        qids = qids[: args.limit]

    rag, index_dir = setup_rag_for_index(args.index)
    out_dir = EXP_DIR / args.out_subdir
    out_dir.mkdir(parents=True, exist_ok=True)

    sem = asyncio.Semaphore(max(1, args.concurrency))
    pending = []
    done = 0
    for idx, qid in enumerate(qids, 1):
        qfile = out_dir / f"Q{qid}.json"
        if qfile.exists():
            done += 1
        else:
            pending.append((idx, qid, qfile))

    print(
        f"[PruneRAG-MiniRAG] index={index_dir.name} | model={model} | total={len(qids)} "
        f"| done={done} | pending={len(pending)} | concurrency={args.concurrency}",
        flush=True,
    )

    async def _worker(idx, qid, qfile):
        nonlocal done
        qitem = qset[qid]
        async with sem:
            print(f"[PRUNERAG START {idx}/{len(qids)}] Q{qid} ({qitem['type']}): {qitem['question'][:80]}", flush=True)
            rec = await run_one_prunerag_mini(
                rag,
                qid,
                qitem["question"],
                base_url,
                model,
                api_key,
                conf_threshold=args.conf_threshold,
                interval=args.interval,
            )
            rec["reference_answer"] = qitem["answer"]
            rec["type"] = qitem["type"]
            rec["index"] = index_dir.name
            write_json(qfile, rec)
            done += 1
            print(
                f"[PRUNERAG DONE {done}/{len(qids)}] Q{qid} ({qitem['type']}) | action={rec['gate_action']} "
                f"| RN={rec['retrieval_calls']} | LLM={rec['llm_calls']} | lat={rec['total_latency_ms']}ms "
                f"| conf={rec['root_token_confidence']}",
                flush=True,
            )

    if pending:
        await asyncio.gather(*(_worker(idx, qid, qfile) for idx, qid, qfile in pending))

    records = [read_json(out_dir / f"Q{qid}.json") for qid in qids]
    n = len(records)
    pruned = sum(1 for r in records if r.get("early_pruned"))
    stats = {
        "method": "prunerag_mini_baseline",
        "index": index_dir.name,
        "n": n,
        "early_pruned_rate": round(pruned / n, 4) if n else 0.0,
        "avg_retrieval_calls": round(sum(r.get("retrieval_calls", 0) for r in records) / n, 2) if n else 0.0,
        "avg_llm_calls": round(sum(r.get("llm_calls", 0) for r in records) / n, 2) if n else 0.0,
        "avg_latency_ms": round(sum(r.get("total_latency_ms", 0) for r in records) / n, 1) if n else 0.0,
    }
    write_json(out_dir / "run_summary.json", stats)
    export_csv(out_dir, qids, qset, EXP_DIR / f"{args.out_subdir}.csv")
    print("\n=== PRUNERAG-MINIRAG BASELINE STATS ===", flush=True)
    print(json.dumps(stats, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
