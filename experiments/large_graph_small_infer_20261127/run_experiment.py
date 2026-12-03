"""Large-Model Graph (LiHua-World-bge-m3, agnes-2.5-flash) + Small-Model Inference (qwen2.5-3b-instruct).

Runs BOTH:
1. Native MiniRAG (mode="mini", top_k=60, standard prompts)
2. Unified Prune-MiniRAG v3 (submodular edge coverage + adaptive pruning + bottom-up backtracing)

Strict isolation:
- Reads LiHua-World-bge-m3 read-only (never mutates index or kv_store_llm_response_cache.json).
- Pure small-model inference: qwen2.5-3b-instruct performs query entity parsing, extraction,
  decomposition, and answer generation (no cached large-model query parsing).
- Per-query atomic JSON checkpoints for full resumability.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from unittest.mock import patch

from dotenv import dotenv_values
import json_repair
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
MULTIHOP_DIR = ROOT / "experiments/native_mini_multihop"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(PROTO_DIR))
sys.path.insert(0, str(MULTIHOP_DIR))

os.environ["LLM_PROFILE"] = "qwen"
os.environ["EMBEDDING_PROFILE"] = "bge_m3"

from minirag import operate
from minirag.base import QueryParam
from minirag.operate import _build_mini_query_context
from minirag.prompt import PROMPTS
from model_config import create_rag
from run_prototype import compute_token_confidence, extract_json_block, read_json, write_json
from run_unified_prune_mini import (
    UNIFIED_DECOMPOSE_SYSTEM,
    UNIFIED_LEAF_EXTRACT_SYSTEM,
    UNIFIED_ROOT_BACKTRACE_SYSTEM,
    compute_temporal_facts,
    distinct_evidence_units,
    indexed_edge_vote,
    is_missing,
    needs_multi_evidence,
)

LIHUA_INDEX = ROOT / "LiHua-World-bge-m3"
LIHUA_QSET = ROOT / "dataset/LiHua-World/qa/query_set.json"

DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def load_qwen_config():
    cfg = dotenv_values(ROOT / ".env", encoding="utf-8-sig")
    base_url = (cfg.get("QWEN_MODEL_BASE_URL") or os.environ.get("QWEN_MODEL_BASE_URL", "")).rstrip("/")
    model = cfg.get("QWEN_MODEL_NAME") or os.environ.get("QWEN_MODEL_NAME", "")
    api_key = cfg.get("QWEN_MODEL_API_KEY") or os.environ.get("QWEN_MODEL_API_KEY", "")
    if not (base_url and model and api_key):
        raise RuntimeError("Missing QWEN_MODEL_BASE_URL, QWEN_MODEL_NAME, or QWEN_MODEL_API_KEY in .env")
    return base_url, model, api_key


def call_qwen_chat(
    base_url: str,
    model: str,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    *,
    max_tokens: int = 2048,
    request_logprobs: bool = False,
    timeout: int = 240,
    max_retries: int = 8,
):
    """Call LM Studio Qwen endpoint directly (no proxy, no json_object response_format)."""
    cur_max_tokens = max_tokens
    cur_sys = system_prompt
    cur_user = user_prompt
    orig_chars = len(system_prompt) + len(user_prompt)
    truncated = False
    last_err = None
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    for attempt in range(1, max_retries + 1):
        payload = {
            "model": model,
            "temperature": 0.0,
            "max_tokens": cur_max_tokens,
            "messages": [
                {"role": "system", "content": cur_sys},
                {"role": "user", "content": cur_user},
            ],
        }
        if request_logprobs:
            payload["logprobs"] = True
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        t0 = time.monotonic()
        try:
            with DIRECT_OPENER.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
            latency_ms = round((time.monotonic() - t0) * 1000, 1)
            obj = json.loads(raw)
            choice = obj["choices"][0]
            content = choice["message"]["content"]
            return {
                "content": content,
                "finish_reason": choice.get("finish_reason"),
                "usage": obj.get("usage"),
                "reported_model": obj.get("model"),
                "latency_ms": latency_ms,
                "has_logprobs": isinstance(choice.get("logprobs"), dict),
                "token_confidence": compute_token_confidence(choice),
                "requested_max_tokens": cur_max_tokens,
                "context_truncated": truncated,
                "original_prompt_chars": orig_chars,
                "used_prompt_chars": len(cur_sys) + len(cur_user),
            }
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")[:1000].replace(api_key, "[REDACTED]")
            last_err = f"HTTP {e.code}: {body}"
            low = body.lower()
            if e.code == 400 and "context" in low:
                delay = min(30, 6 * attempt)
                cur_chars = len(cur_sys) + len(cur_user)
                if attempt >= 3:
                    # Prompt itself exceeds Qwen2.5-3B's 32768 context limit; trim lowest-ranked tail
                    if len(cur_sys) >= len(cur_user):
                        cur_sys = cur_sys[: int(len(cur_sys) * 0.85)] + "\n[...truncated to fit 32k context...]"
                    else:
                        cur_user = cur_user[: int(len(cur_user) * 0.85)] + "\n[...truncated to fit 32k context...]"
                    truncated = True
                    if cur_max_tokens > 512:
                        cur_max_tokens = 512
                print(
                    f"  [QWEN CTX] attempt={attempt} chars={cur_chars} max_tokens={cur_max_tokens} "
                    f"truncated={truncated}; sleep {delay}s",
                    flush=True,
                )
                time.sleep(delay)
                continue
            if e.code in (408, 429, 500, 502, 503, 504) or (
                e.code == 400 and any(k in low for k in ("model reloaded", "terminated", "fetch failed"))
            ):
                delay = min(60, 5 * attempt)
                print(f"  [QWEN RETRY] attempt={attempt} {last_err[:160]}; sleep {delay}s", flush=True)
                time.sleep(delay)
                continue
            raise RuntimeError(last_err) from None
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
            last_err = f"{type(e).__name__}: {e}"
            delay = min(60, 5 * attempt)
            print(f"  [QWEN NET RETRY] attempt={attempt} {last_err[:160]}; sleep {delay}s", flush=True)
            time.sleep(delay)
    raise RuntimeError(f"call_qwen_chat failed after {max_retries} retries: {last_err}")


class TokenBudgetGate:
    """Bounds total in-flight prompt tokens so concurrent requests fit LM Studio's 32768 unified KV cache."""

    def __init__(self, max_tokens: int = 24000):
        self.max_tokens = max_tokens
        self.in_flight = 0
        self._cond = asyncio.Condition()

    async def acquire(self, est_tokens: int) -> int:
        cost = min(max(512, est_tokens), self.max_tokens)
        async with self._cond:
            while self.in_flight > 0 and self.in_flight + cost > self.max_tokens:
                await self._cond.wait()
            self.in_flight += cost
        return cost

    async def release(self, cost: int):
        async with self._cond:
            self.in_flight = max(0, self.in_flight - cost)
            self._cond.notify_all()


_KV_GATE: TokenBudgetGate | None = None


async def call_qwen_chat_async(base_url, model, api_key, system_prompt, user_prompt, **kwargs):
    global _KV_GATE
    if _KV_GATE is None:
        _KV_GATE = TokenBudgetGate(max_tokens=24000)
    # Conservative char->token estimate (~3.5 chars/token) plus output headroom
    est_tokens = int((len(system_prompt) + len(user_prompt)) / 3.5) + min(kwargs.get("max_tokens", 1024), 1024)
    cost = await _KV_GATE.acquire(est_tokens)
    try:
        return await asyncio.to_thread(
            call_qwen_chat, base_url, model, api_key, system_prompt, user_prompt, **kwargs
        )
    finally:
        await _KV_GATE.release(cost)


async def qwen_retrieve(
    rag,
    query: str,
    base_url: str,
    model: str,
    api_key: str,
    *,
    top_k: int = 60,
    submodular: bool = False,
    override_entities: list[str] | None = None,
    interval: float = 0.0,
):
    type_pool, _ = await rag.chunk_entity_relation_graph.get_types()
    if override_entities is None:
        kw_prompt = PROMPTS["minirag_query2kwd"].format(query=query, TYPE_POOL=type_pool)
        res = await call_qwen_chat_async(
            base_url,
            model,
            api_key,
            "You are a precise keyword and entity extractor. Return valid JSON only.",
            kw_prompt,
            max_tokens=512,
        )
        if interval > 0:
            await asyncio.sleep(interval)
        kw_data = json_repair.loads(res["content"])
        if not isinstance(kw_data, dict):
            kw_data = {}
        type_keywords = kw_data.get("answer_type_keywords", [])
        entities_from_query = kw_data.get("entities_from_query", [])[:5]
    else:
        type_keywords = []
        entities_from_query = override_entities[:5]

    if not isinstance(type_keywords, list):
        type_keywords = [str(type_keywords)] if type_keywords else []
    if not isinstance(entities_from_query, list):
        entities_from_query = [str(entities_from_query)] if entities_from_query else []
    entities_from_query = [str(e).strip() for e in entities_from_query if str(e).strip()]
    type_keywords = [str(t).strip() for t in type_keywords if str(t).strip()]
    if not entities_from_query:
        entities_from_query = [query]

    qparam = QueryParam(
        mode="mini",
        only_need_context=True,
        top_k=top_k,
        mini_submodular_edge_coverage=submodular,
        mini_accumulate_path_sources=submodular,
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


async def run_one_native(rag, qid: str, question: str, base_url: str, model: str, api_key: str, *, interval: float = 0.0):
    t0 = time.monotonic()
    ret = await qwen_retrieve(
        rag, question, base_url, model, api_key, top_k=60, submodular=False, interval=interval
    )
    ctx = ret["context"]
    if ctx:
        sys_p = PROMPTS["rag_response"].format(
            context_data=ctx,
            response_type=QueryParam().response_type,
        )
        ans_res = await call_qwen_chat_async(
            base_url, model, api_key, sys_p, question, max_tokens=1024, request_logprobs=True
        )
        answer = ans_res["content"]
        conf = ans_res["token_confidence"]
        usage = ans_res["usage"]
        finish_reason = ans_res["finish_reason"]
        ctx_truncated = ans_res.get("context_truncated", False)
    else:
        answer = PROMPTS["fail_response"]
        conf = None
        usage = None
        finish_reason = "no_context"
        ctx_truncated = False
    if interval > 0:
        await asyncio.sleep(interval)
    return {
        "query_id": qid,
        "method": "native_mini_qwen3b_on_large_graph",
        "question": question,
        "entities_from_query": ret["entities_from_query"],
        "type_keywords": ret["type_keywords"],
        "context": ctx,
        "context_truncated": ctx_truncated,
        "answer": answer,
        "token_confidence": conf,
        "usage": usage,
        "finish_reason": finish_reason,
        "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
    }


async def run_one_prune(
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

    root_ret = await qwen_retrieve(
        rag, question, base_url, model, api_key, top_k=root_top_k, submodular=True, interval=interval
    )
    root_ctx = root_ret["context"]

    # Step 0: Root Fast Path
    root_leaf = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        UNIFIED_LEAF_EXTRACT_SYSTEM,
        f"Query:\n{question}\n\nRetrieved Graph & Sources:\n{root_ctx}",
        max_tokens=2048,
        request_logprobs=True,
    )
    root_leaf_obj = extract_json_block(root_leaf["content"])
    if interval > 0:
        await asyncio.sleep(interval)

    root_conf = root_leaf["token_confidence"] or 0.0
    root_missing = is_missing(root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else "parse_error")
    has_cards = bool(isinstance(root_leaf_obj, dict) and root_leaf_obj.get("evidence_cards"))
    multi_q = needs_multi_evidence(question)
    n_distinct = distinct_evidence_units(root_leaf_obj)
    cov_ok = (n_distinct >= 2) if multi_q else has_cards

    if root_conf >= conf_threshold and not root_missing and cov_ok:
        print(f"  [EARLY PRUNE Q{qid}] conf={root_conf:.3f}, distinct={n_distinct} (multi={multi_q})", flush=True)
        early_payload = [{"branch_id": "B0_root", "sub_query": question, "leaf_result": root_leaf_obj}]
        tfacts = compute_temporal_facts(early_payload)
        user_msg = (
            f"Original Question:\n{question}\n\n"
            f"Evidence Cards (Root Early-Pruned):\n{json.dumps(early_payload, ensure_ascii=False, indent=2)}"
        )
        if tfacts:
            user_msg += f"\n\nVerified Symbolic Temporal Arithmetic:\n{json.dumps(tfacts, ensure_ascii=False, indent=2)}"
        agg_res = await call_qwen_chat_async(
            base_url, model, api_key, UNIFIED_ROOT_BACKTRACE_SYSTEM, user_msg,
            max_tokens=1024, request_logprobs=True,
        )
        if interval > 0:
            await asyncio.sleep(interval)
        return {
            "query_id": qid,
            "method": "unified_prune_mini_v3_qwen3b_on_large_graph",
            "question": question,
            "early_pruned": True,
            "retrieval_calls": retrieval_calls,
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
            "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
        }

    # Step 1: Adaptive 2-Way Decomposition
    print(f"  [EXPAND Q{qid}] conf={root_conf:.3f}, missing={root_missing}, distinct={n_distinct} -> decomposing", flush=True)
    dec_res = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        UNIFIED_DECOMPOSE_SYSTEM,
        f"Question:\n{question}\n\nInitial Attempt Missing Info:\n{root_leaf_obj.get('missing_info') if isinstance(root_leaf_obj, dict) else 'low confidence'}",
        max_tokens=1024,
    )
    dec_obj = extract_json_block(dec_res["content"])
    if interval > 0:
        await asyncio.sleep(interval)

    sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
    branches = []

    if isinstance(dec_obj, dict) and dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
        for idx, sq in enumerate(sub_queries[:2], start=1):
            sq = str(sq)
            print(f"  [Q{qid} Branch {idx}] {sq[:100]}", flush=True)
            ret = await qwen_retrieve(
                rag, sq, base_url, model, api_key, top_k=sub_top_k, submodular=True, interval=interval
            )
            retrieval_calls += 1
            leaf_res = await call_qwen_chat_async(
                base_url,
                model,
                api_key,
                UNIFIED_LEAF_EXTRACT_SYSTEM,
                f"Sub-query:\n{sq}\n\nRetrieved Graph & Sources:\n{ret['context']}",
                max_tokens=2048,
                request_logprobs=True,
            )
            leaf_obj = extract_json_block(leaf_res["content"])
            if interval > 0:
                await asyncio.sleep(interval)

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
                print(f"  [Q{qid} Branch {idx} Fallback] conf={b_conf:.3f}, ents={fb_ents}", flush=True)
                fb_ret = await qwen_retrieve(
                    rag, sq, base_url, model, api_key, top_k=sub_top_k, submodular=True,
                    override_entities=[str(e) for e in fb_ents], interval=interval,
                )
                retrieval_calls += 1
                fb_leaf = await call_qwen_chat_async(
                    base_url,
                    model,
                    api_key,
                    UNIFIED_LEAF_EXTRACT_SYSTEM,
                    f"Sub-query:\n{sq}\n\nEntity-Focused Retrieved Graph & Sources:\n{fb_ret['context']}",
                    max_tokens=2048,
                    request_logprobs=True,
                )
                if interval > 0:
                    await asyncio.sleep(interval)
                branch_rec["entity_fallback_used"] = True
                branch_rec["fallback_entities"] = fb_ents
                branch_rec["fallback_result"] = extract_json_block(fb_leaf["content"])
                branch_rec["fallback_confidence"] = fb_leaf["token_confidence"]
            branches.append(branch_rec)
    else:
        fb_ents = root_leaf_obj.get("fallback_entities") if isinstance(root_leaf_obj, dict) else None
        if isinstance(fb_ents, list) and fb_ents:
            print(f"  [Q{qid} Root Fallback] ents={fb_ents}", flush=True)
            fb_ret = await qwen_retrieve(
                rag, question, base_url, model, api_key, top_k=sub_top_k, submodular=True,
                override_entities=[str(e) for e in fb_ents], interval=interval,
            )
            retrieval_calls += 1
            fb_leaf = await call_qwen_chat_async(
                base_url,
                model,
                api_key,
                UNIFIED_LEAF_EXTRACT_SYSTEM,
                f"Query:\n{question}\n\nEntity-Focused Retrieved Graph & Sources:\n{fb_ret['context']}",
                max_tokens=2048,
                request_logprobs=True,
            )
            if interval > 0:
                await asyncio.sleep(interval)
            branches.append({
                "branch_id": "B_ENT",
                "sub_query": question,
                "entities_from_query": fb_ents,
                "leaf_confidence": fb_leaf["token_confidence"],
                "leaf_result": extract_json_block(fb_leaf["content"]),
                "entity_fallback_used": True,
            })

    # Step 3: Root-Preserving Backtracing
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
        base_url, model, api_key, UNIFIED_ROOT_BACKTRACE_SYSTEM, user_msg,
        max_tokens=1024, request_logprobs=True,
    )
    if interval > 0:
        await asyncio.sleep(interval)
    return {
        "query_id": qid,
        "method": "unified_prune_mini_v3_qwen3b_on_large_graph",
        "question": question,
        "early_pruned": False,
        "retrieval_calls": retrieval_calls,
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
        "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
    }


def setup_rag():
    torch.set_num_threads(4)
    with patch("minirag.minirag.set_logger"):
        rag = create_rag(str(LIHUA_INDEX))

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


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("native", "prune", "both"), default="both")
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--interval", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    base_url, model, api_key = load_qwen_config()
    qset = read_json(LIHUA_QSET)
    items = [
        {
            "qid": qid,
            "question": qset[qid]["question"],
            "reference_answer": qset[qid]["answer"],
            "qtype": qset[qid].get("type", "unknown"),
        }
        for qid in sorted(qset.keys(), key=int)
    ]
    if args.limit > 0:
        items = items[: args.limit]

    print(
        f"Loaded {len(items)} LiHua-World queries | Index={LIHUA_INDEX.name} "
        f"| InferModel={model} | Concurrency={args.concurrency}",
        flush=True,
    )
    rag = setup_rag()
    sem = asyncio.Semaphore(max(1, args.concurrency))

    if args.stage in ("native", "both"):
        native_dir = EXP_DIR / "native_mini"
        native_dir.mkdir(parents=True, exist_ok=True)
        pending = []
        done = 0
        for idx, item in enumerate(items, 1):
            qfile = native_dir / f"Q{item['qid']}.json"
            if qfile.exists():
                done += 1
            else:
                pending.append((idx, item, qfile))
        print(f"[NATIVE] already_done={done}/{len(items)}, pending={len(pending)}", flush=True)

        async def _native_worker(idx, item, qfile):
            nonlocal done
            qid = item["qid"]
            async with sem:
                print(f"[NATIVE START {idx}/{len(items)}] Q{qid} ({item['qtype']}): {item['question'][:85]}", flush=True)
                rec = await run_one_native(rag, qid, item["question"], base_url, model, api_key, interval=args.interval)
                rec["reference_answer"] = item["reference_answer"]
                rec["type"] = item["qtype"]
                write_json(qfile, rec)
                done += 1
                print(
                    f"[NATIVE DONE {done}/{len(items)}] Q{qid} | lat={rec['total_latency_ms']}ms "
                    f"| conf={rec['token_confidence']}",
                    flush=True,
                )

        if pending:
            await asyncio.gather(*(_native_worker(idx, item, qfile) for idx, item, qfile in pending))
        print(f"\n=== NATIVE STAGE COMPLETE ({done}/{len(items)}) ===", flush=True)

    if args.stage in ("prune", "both"):
        prune_dir = EXP_DIR / "unified_prune_mini"
        prune_dir.mkdir(parents=True, exist_ok=True)
        pending = []
        done = 0
        for idx, item in enumerate(items, 1):
            qfile = prune_dir / f"Q{item['qid']}_prune_mini.json"
            if qfile.exists():
                done += 1
            else:
                pending.append((idx, item, qfile))
        print(f"[PRUNE] already_done={done}/{len(items)}, pending={len(pending)}", flush=True)

        async def _prune_worker(idx, item, qfile):
            nonlocal done
            qid = item["qid"]
            async with sem:
                print(f"[PRUNE START {idx}/{len(items)}] Q{qid} ({item['qtype']}): {item['question'][:85]}", flush=True)
                rec = await run_one_prune(
                    rag, qid, item["question"], base_url, model, api_key, interval=args.interval
                )
                rec["reference_answer"] = item["reference_answer"]
                rec["type"] = item["qtype"]
                write_json(qfile, rec)
                done += 1
                print(
                    f"[PRUNE DONE {done}/{len(items)}] Q{qid} | early_pruned={rec['early_pruned']} "
                    f"| RN={rec['retrieval_calls']} | lat={rec['total_latency_ms']}ms | conf={rec['root_token_confidence']}",
                    flush=True,
                )

        orig_edge_vote = operate.edge_vote_path
        operate.edge_vote_path = indexed_edge_vote
        try:
            if pending:
                await asyncio.gather(*(_prune_worker(idx, item, qfile) for idx, item, qfile in pending))
        finally:
            operate.edge_vote_path = orig_edge_vote

        records = [read_json(prune_dir / f"Q{item['qid']}_prune_mini.json") for item in items]
        n = len(records)
        pruned = sum(1 for r in records if r.get("early_pruned"))
        stats = {
            "n": n,
            "early_pruned_count": pruned,
            "early_pruned_rate": round(pruned / n, 4) if n else 0.0,
            "avg_retrieval_calls": round(sum(r.get("retrieval_calls", 0) for r in records) / n, 2) if n else 0.0,
            "avg_latency_ms": round(sum(r.get("total_latency_ms", 0) for r in records) / n, 1) if n else 0.0,
        }
        write_json(prune_dir / "prune_mini_summary.json", {"stats": stats})
        print(f"\n=== PRUNE STAGE COMPLETE ({n}/{len(items)}) ===", flush=True)
        print(json.dumps(stats, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
