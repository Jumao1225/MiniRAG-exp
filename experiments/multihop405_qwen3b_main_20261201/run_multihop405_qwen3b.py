"""MultiHop-RAG 405 Main-Table Suite on Qwen2.5-3B (Small-Model Inference on Large Graph).

Runs three apples-to-apples arms on experiments/native_mini_multihop/index (405 dev queries):
1. native     : Native MiniRAG (submodular=False, standard rag_response prompt)
2. prunerag   : PruneRAG-MiniRAG Direct Baseline (submodular=False, Eq.4 confidence 2-way pruning + plain-text summary backtracing)
3. covertrace : CoverTrace-RAG / Unified v3 (submodular=True, structured event-witness cards, coverage gate, B0_root backtracing, symbolic temporal arithmetic)

Strict isolation: read-only index, atomic per-query JSON checkpoints, 24k/18k SLM context capping.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
MULTIHOP_DIR = ROOT / "experiments/native_mini_multihop"
LARGE_EXP = ROOT / "experiments/large_graph_small_infer_20261127"
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
GG_DIR = ROOT / "experiments/graphgate_main_table_20261129"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(MULTIHOP_DIR))
sys.path.insert(0, str(LARGE_EXP))
sys.path.insert(0, str(PROTO_DIR))
sys.path.insert(0, str(GG_DIR))

os.environ["LLM_PROFILE"] = "qwen"
os.environ["EMBEDDING_PROFILE"] = "bge_m3"

from minirag import operate
from minirag.base import QueryParam
from minirag.prompt import PROMPTS
from model_config import create_rag
import paired
from run_experiment import (
    call_qwen_chat_async,
    indexed_edge_vote,
    load_qwen_config,
    qwen_retrieve,
)
from run_prototype import extract_json_block, read_json, write_json
from run_prunerag_mini_baseline import (
    PRUNERAG_BACKTRACE_AGG_SYSTEM,
    PRUNERAG_DECOMPOSE_SYSTEM,
    PRUNERAG_ENTITY_ANCHOR_SYSTEM,
    PRUNERAG_LEAF_SUMMARY_SYSTEM,
    PRUNERAG_NODE_ANSWER_SYSTEM,
    cap_context_for_slm,
)
from run_unified_prune_mini import (
    UNIFIED_DECOMPOSE_SYSTEM,
    UNIFIED_LEAF_EXTRACT_SYSTEM,
    UNIFIED_ROOT_BACKTRACE_SYSTEM,
    compute_temporal_facts,
    distinct_evidence_units,
    is_missing,
    needs_multi_evidence,
)

MH_INDEX = MULTIHOP_DIR / "index"


def setup_mh_rag():
    torch.set_num_threads(4)
    with patch("minirag.minirag.set_logger"):
        rag = create_rag(str(MH_INDEX))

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
    return rag


def _add_usage(acc: dict, usage: dict | None):
    if not isinstance(usage, dict):
        return
    acc["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
    acc["completion_tokens"] += int(usage.get("completion_tokens") or 0)


async def run_one_native(rag, qid: str, question: str, base_url: str, model: str, api_key: str):
    t0 = time.monotonic()
    usage_acc = {"prompt_tokens": 0, "completion_tokens": 0}
    ret = await qwen_retrieve(rag, question, base_url, model, api_key, top_k=60, submodular=False)
    ctx = cap_context_for_slm(ret["context"], 24000)
    if ctx:
        sys_p = PROMPTS["rag_response"].format(
            context_data=ctx,
            response_type=QueryParam().response_type,
        )
        ans_res = await call_qwen_chat_async(
            base_url, model, api_key, sys_p, question, max_tokens=512, request_logprobs=True
        )
        _add_usage(usage_acc, ans_res.get("usage"))
        answer = ans_res["content"]
        conf = ans_res["token_confidence"]
    else:
        answer = PROMPTS["fail_response"]
        conf = None

    return {
        "query_id": qid,
        "method": "native_mini_mh405_qwen3b",
        "question": question,
        "retrieval_calls": 1,
        "llm_calls": 2,
        "entities_from_query": ret["entities_from_query"],
        "context": ctx,
        "answer": answer,
        "token_confidence": conf,
        "usage": usage_acc,
        "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
    }


async def run_one_prunerag(
    rag, qid: str, question: str, base_url: str, model: str, api_key: str, *, conf_threshold: float = 0.85
):
    t0 = time.monotonic()
    retrieval_calls = 1
    llm_calls = 1
    usage_acc = {"prompt_tokens": 0, "completion_tokens": 0}

    root_ret = await qwen_retrieve(rag, question, base_url, model, api_key, top_k=60, submodular=False)
    root_ctx = cap_context_for_slm(root_ret["context"], 24000)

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
    _add_usage(usage_acc, root_ans_res.get("usage"))
    root_conf = root_ans_res["token_confidence"] if root_ans_res["token_confidence"] is not None else 0.0

    if root_conf >= conf_threshold:
        return {
            "query_id": qid,
            "method": "prunerag_mini_mh405_qwen3b",
            "question": question,
            "early_pruned": True,
            "retrieval_calls": retrieval_calls,
            "llm_calls": llm_calls,
            "root_entities": root_ret["entities_from_query"],
            "root_fast_path": {
                "root_confidence": root_conf,
                "root_leaf_result": {"plain_summary": root_ans_res["content"]},
            },
            "branches": [],
            "answer": root_ans_res["content"],
            "root_token_confidence": root_conf,
            "usage": usage_acc,
            "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
        }

    dec_res = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        PRUNERAG_DECOMPOSE_SYSTEM,
        f"Question:\n{question}\n\nInitial Low-Confidence Answer:\n{root_ans_res['content']}",
        max_tokens=512,
    )
    llm_calls += 1
    _add_usage(usage_acc, dec_res.get("usage"))
    dec_obj = extract_json_block(dec_res["content"])
    sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
    branches = []

    if isinstance(dec_obj, dict) and dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
        for idx, sq in enumerate(sub_queries[:2], start=1):
            sq = str(sq).strip()
            ret = await qwen_retrieve(rag, sq, base_url, model, api_key, top_k=20, submodular=False)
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
            _add_usage(usage_acc, leaf_res.get("usage"))
            leaf_conf = leaf_res["token_confidence"] if leaf_res["token_confidence"] is not None else 0.0
            branch_rec = {
                "branch_id": f"B{idx}",
                "sub_query": sq,
                "leaf_confidence": leaf_conf,
                "leaf_result": {"plain_summary": leaf_res["content"]},
                "entity_fallback_used": False,
            }
            if leaf_conf < conf_threshold:
                ent_res = await call_qwen_chat_async(
                    base_url, model, api_key, PRUNERAG_ENTITY_ANCHOR_SYSTEM, f"Sub-query:\n{sq}", max_tokens=256
                )
                llm_calls += 1
                _add_usage(usage_acc, ent_res.get("usage"))
                ent_obj = extract_json_block(ent_res["content"])
                anchors = ent_obj.get("entity_anchors") if isinstance(ent_obj, dict) else None
                if isinstance(anchors, list) and anchors:
                    fb_ret = await qwen_retrieve(
                        rag, sq, base_url, model, api_key, top_k=20, submodular=False,
                        override_entities=[str(e) for e in anchors[:3]],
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
                    _add_usage(usage_acc, fb_sum.get("usage"))
                    branch_rec["entity_fallback_used"] = True
                    branch_rec["fallback_result"] = {"plain_summary": fb_sum["content"]}
            branches.append(branch_rec)
    else:
        anchors = dec_obj.get("entity_anchors") if isinstance(dec_obj, dict) else None
        if not (isinstance(anchors, list) and anchors):
            anchors = root_ret["entities_from_query"]
        if anchors:
            fb_ret = await qwen_retrieve(
                rag, question, base_url, model, api_key, top_k=20, submodular=False,
                override_entities=[str(e) for e in anchors[:3]],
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
            _add_usage(usage_acc, fb_sum.get("usage"))
            branches.append(
                {
                    "branch_id": "B_ENT",
                    "sub_query": question,
                    "leaf_result": {"plain_summary": fb_sum["content"]},
                    "entity_fallback_used": True,
                }
            )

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
    _add_usage(usage_acc, agg_res.get("usage"))

    return {
        "query_id": qid,
        "method": "prunerag_mini_mh405_qwen3b",
        "question": question,
        "early_pruned": False,
        "retrieval_calls": retrieval_calls,
        "llm_calls": llm_calls,
        "root_entities": root_ret["entities_from_query"],
        "root_fast_path": {
            "root_confidence": root_conf,
            "root_leaf_result": {"plain_summary": root_ans_res["content"]},
        },
        "decomposition": dec_obj,
        "branches": branches,
        "answer": agg_res["content"],
        "root_token_confidence": agg_res["token_confidence"],
        "usage": usage_acc,
        "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
    }


async def run_one_covertrace_v3(
    rag, qid: str, question: str, base_url: str, model: str, api_key: str, *, conf_threshold: float = 0.85
):
    t0 = time.monotonic()
    retrieval_calls = 1
    llm_calls = 1
    usage_acc = {"prompt_tokens": 0, "completion_tokens": 0}

    root_ret = await qwen_retrieve(rag, question, base_url, model, api_key, top_k=60, submodular=True)
    root_ctx = cap_context_for_slm(root_ret["context"], 24000)

    root_leaf = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        UNIFIED_LEAF_EXTRACT_SYSTEM,
        f"Query:\n{question}\n\nRetrieved Graph & Sources:\n{root_ctx}",
        max_tokens=1536,
        request_logprobs=True,
    )
    llm_calls += 1
    _add_usage(usage_acc, root_leaf.get("usage"))
    root_leaf_obj = extract_json_block(root_leaf["content"])

    root_conf = root_leaf["token_confidence"] or 0.0
    root_missing = is_missing(root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else "parse_error")
    has_cards = bool(isinstance(root_leaf_obj, dict) and root_leaf_obj.get("evidence_cards"))
    multi_q = needs_multi_evidence(question)
    n_distinct = distinct_evidence_units(root_leaf_obj)
    cov_ok = (n_distinct >= 2) if multi_q else has_cards

    if root_conf >= conf_threshold and not root_missing and cov_ok:
        early_payload = [{"branch_id": "B0_root", "sub_query": question, "leaf_result": root_leaf_obj}]
        tfacts = compute_temporal_facts(early_payload)
        user_msg = (
            f"Original Question:\n{question}\n\n"
            f"Evidence Cards (Root Early-Pruned):\n{json.dumps(early_payload, ensure_ascii=False, indent=2)}"
        )
        if tfacts:
            user_msg += f"\n\nVerified Symbolic Temporal Arithmetic:\n{json.dumps(tfacts, ensure_ascii=False, indent=2)}"
        agg_res = await call_qwen_chat_async(
            base_url, model, api_key, UNIFIED_ROOT_BACKTRACE_SYSTEM, user_msg, max_tokens=512, request_logprobs=True
        )
        llm_calls += 1
        _add_usage(usage_acc, agg_res.get("usage"))
        return {
            "query_id": qid,
            "method": "covertrace_v3_mh405_qwen3b",
            "question": question,
            "early_pruned": True,
            "retrieval_calls": retrieval_calls,
            "llm_calls": llm_calls,
            "root_entities": root_ret["entities_from_query"],
            "root_fast_path": {
                "root_leaf_confidence": root_conf,
                "root_missing": root_missing,
                "distinct_units": n_distinct,
                "root_leaf_result": root_leaf_obj,
            },
            "decomposition": None,
            "branches": [],
            "answer": agg_res["content"],
            "root_token_confidence": agg_res["token_confidence"],
            "usage": usage_acc,
            "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
        }

    dec_res = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        UNIFIED_DECOMPOSE_SYSTEM,
        f"Question:\n{question}\n\nInitial Attempt Missing Info:\n{root_leaf_obj.get('missing_info') if isinstance(root_leaf_obj, dict) else 'low confidence'}",
        max_tokens=512,
    )
    llm_calls += 1
    _add_usage(usage_acc, dec_res.get("usage"))
    dec_obj = extract_json_block(dec_res["content"])
    sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
    branches = []

    if isinstance(dec_obj, dict) and dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
        for idx, sq in enumerate(sub_queries[:2], start=1):
            sq = str(sq)
            ret = await qwen_retrieve(rag, sq, base_url, model, api_key, top_k=20, submodular=True)
            retrieval_calls += 1
            llm_calls += 1
            leaf_res = await call_qwen_chat_async(
                base_url,
                model,
                api_key,
                UNIFIED_LEAF_EXTRACT_SYSTEM,
                f"Sub-query:\n{sq}\n\nRetrieved Graph & Sources:\n{cap_context_for_slm(ret['context'], 18000)}",
                max_tokens=1536,
                request_logprobs=True,
            )
            llm_calls += 1
            _add_usage(usage_acc, leaf_res.get("usage"))
            leaf_obj = extract_json_block(leaf_res["content"])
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
            if b_missing and isinstance(fb_ents, list) and fb_ents and b_conf < conf_threshold:
                fb_ret = await qwen_retrieve(
                    rag, sq, base_url, model, api_key, top_k=20, submodular=True,
                    override_entities=[str(e) for e in fb_ents],
                )
                retrieval_calls += 1
                fb_leaf = await call_qwen_chat_async(
                    base_url,
                    model,
                    api_key,
                    UNIFIED_LEAF_EXTRACT_SYSTEM,
                    f"Sub-query:\n{sq}\n\nEntity-Focused Retrieved Graph & Sources:\n{cap_context_for_slm(fb_ret['context'], 18000)}",
                    max_tokens=1536,
                    request_logprobs=True,
                )
                llm_calls += 1
                _add_usage(usage_acc, fb_leaf.get("usage"))
                branch_rec["entity_fallback_used"] = True
                branch_rec["fallback_entities"] = fb_ents
                branch_rec["fallback_result"] = extract_json_block(fb_leaf["content"])
                branch_rec["fallback_confidence"] = fb_leaf["token_confidence"]
            branches.append(branch_rec)
    else:
        fb_ents = root_leaf_obj.get("fallback_entities") if isinstance(root_leaf_obj, dict) else None
        if isinstance(fb_ents, list) and fb_ents:
            fb_ret = await qwen_retrieve(
                rag, question, base_url, model, api_key, top_k=20, submodular=True,
                override_entities=[str(e) for e in fb_ents],
            )
            retrieval_calls += 1
            fb_leaf = await call_qwen_chat_async(
                base_url,
                model,
                api_key,
                UNIFIED_LEAF_EXTRACT_SYSTEM,
                f"Query:\n{question}\n\nEntity-Focused Retrieved Graph & Sources:\n{cap_context_for_slm(fb_ret['context'], 18000)}",
                max_tokens=1536,
                request_logprobs=True,
            )
            llm_calls += 1
            _add_usage(usage_acc, fb_leaf.get("usage"))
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

    payload = [
        {"branch_id": "B0_root", "sub_query": question, "leaf_confidence": root_conf, "leaf_result": root_leaf_obj}
    ]
    for b in branches:
        entry = {
            "branch_id": b["branch_id"],
            "sub_query": b["sub_query"],
            "leaf_confidence": b["leaf_confidence"],
            "leaf_result": b["leaf_result"],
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

    agg_res = await call_qwen_chat_async(
        base_url, model, api_key, UNIFIED_ROOT_BACKTRACE_SYSTEM, user_msg, max_tokens=512, request_logprobs=True
    )
    llm_calls += 1
    _add_usage(usage_acc, agg_res.get("usage"))

    return {
        "query_id": qid,
        "method": "covertrace_v3_mh405_qwen3b",
        "question": question,
        "early_pruned": False,
        "retrieval_calls": retrieval_calls,
        "llm_calls": llm_calls,
        "root_entities": root_ret["entities_from_query"],
        "root_fast_path": {
            "root_leaf_confidence": root_conf,
            "root_missing": root_missing,
            "distinct_units": n_distinct,
            "root_leaf_result": root_leaf_obj,
        },
        "decomposition": dec_obj,
        "branches": branches,
        "answer": agg_res["content"],
        "root_token_confidence": agg_res["token_confidence"],
        "usage": usage_acc,
        "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
    }


async def main():
    ap = argparse.ArgumentParser(description="MultiHop-RAG 405 Qwen2.5-3B Runner")
    ap.add_argument("--arm", choices=("native", "prunerag", "covertrace"), required=True)
    ap.add_argument("--out-subdir", default="")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--qids", default="")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    base_url, model, api_key = load_qwen_config()
    raw_q = paired.verify_dev("dev_queries.json")
    gold_map = {str(q["qid"]): q for q in paired.verify_dev("dev_evaluation.json")}
    items = [
        {
            "qid": str(q["qid"]),
            "question": q["question"],
            "reference_answer": gold_map[str(q["qid"])]["answer"],
            "qtype": gold_map[str(q["qid"])].get("question_type", "unknown"),
        }
        for q in raw_q
    ]
    if args.qids.strip():
        wanted = {x.strip() for x in args.qids.split(",") if x.strip()}
        items = [it for it in items if it["qid"] in wanted]
    if args.limit > 0:
        items = items[: args.limit]

    subdir = args.out_subdir or args.arm
    out_dir = EXP_DIR / subdir
    out_dir.mkdir(parents=True, exist_ok=True)

    rag = setup_mh_rag()
    sem = asyncio.Semaphore(max(1, args.concurrency))
    pending = []
    done = 0
    for idx, it in enumerate(items, 1):
        qf = out_dir / f"Q{it['qid']}.json"
        if qf.exists():
            done += 1
        else:
            pending.append((idx, it, qf))

    print(
        f"[MH405-{args.arm}] index={MH_INDEX.name} | model={model} | total={len(items)} "
        f"| done={done} | pending={len(pending)} | concurrency={args.concurrency}",
        flush=True,
    )

    async def _worker(idx, it, qf):
        nonlocal done
        qid = it["qid"]
        async with sem:
            print(f"[MH405-{args.arm} START {idx}/{len(items)}] Q{qid} ({it['qtype']}): {it['question'][:80]}", flush=True)
            if args.arm == "native":
                rec = await run_one_native(rag, qid, it["question"], base_url, model, api_key)
            elif args.arm == "prunerag":
                rec = await run_one_prunerag(rag, qid, it["question"], base_url, model, api_key)
            else:
                rec = await run_one_covertrace_v3(rag, qid, it["question"], base_url, model, api_key)
            rec["reference_answer"] = it["reference_answer"]
            rec["question_type"] = it["qtype"]
            write_json(qf, rec)
            done += 1
            print(
                f"[MH405-{args.arm} DONE {done}/{len(items)}] Q{qid} ({it['qtype']}) "
                f"| RN={rec['retrieval_calls']} | LLM={rec['llm_calls']} | lat={rec['total_latency_ms']}ms",
                flush=True,
            )

    orig_edge_vote = operate.edge_vote_path
    if args.arm == "covertrace":
        operate.edge_vote_path = indexed_edge_vote
    try:
        if pending:
            await asyncio.gather(*(_worker(idx, it, qf) for idx, it, qf in pending))
    finally:
        operate.edge_vote_path = orig_edge_vote

    records = [read_json(out_dir / f"Q{it['qid']}.json") for it in items]
    n = len(records)
    stats = {
        "dataset": "MultiHop-RAG-405",
        "arm": args.arm,
        "model": model,
        "n": n,
        "early_pruned_rate": round(sum(1 for r in records if r.get("early_pruned")) / n, 4) if n else 0.0,
        "avg_retrieval_calls": round(sum(r.get("retrieval_calls", 0) for r in records) / n, 2) if n else 0.0,
        "avg_llm_calls": round(sum(r.get("llm_calls", 0) for r in records) / n, 2) if n else 0.0,
        "avg_prompt_tokens": round(sum((r.get("usage") or {}).get("prompt_tokens", 0) for r in records) / n, 1) if n else 0.0,
        "avg_completion_tokens": round(sum((r.get("usage") or {}).get("completion_tokens", 0) for r in records) / n, 1) if n else 0.0,
        "avg_latency_ms": round(sum(r.get("total_latency_ms", 0) for r in records) / n, 1) if n else 0.0,
    }
    write_json(out_dir / "run_summary.json", stats)
    print(f"\n=== MH405-{args.arm} SUMMARY ===", flush=True)
    print(json.dumps(stats, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
