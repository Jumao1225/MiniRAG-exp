"""Unified MiniLM (all-MiniLM-L6-v2, 384-dim) Qwen2.5-3B Experiment Runner.

Supports 3 suites x 3 arms, strictly pinned to EMBEDDING_PROFILE="minilm" (384-dim):
  Suites:
    - lihua_small : LiHua-World-qwen3b-minilm (637 queries)
    - lihua_large : LiHua-World-large-minilm  (637 queries, Agnes KG + MiniLM embeddings)
    - mh405       : experiments/native_mini_multihop/index_minilm (405 queries, Agnes KG + MiniLM embeddings)
  Arms:
    - native      : Native MiniRAG (submodular=False)
    - prunerag    : PruneRAG-MiniRAG Direct Baseline (submodular=False, Eq.4 2-way prune + plain-text backtracing)
    - covertrace  : CoverTrace-RAG / Unified v3 (submodular=True, structured witness cards, coverage gate, B0_root, symbolic temporal)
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
MH405_DIR = ROOT / "experiments/multihop405_qwen3b_main_20261201"
MULTIHOP_DIR = ROOT / "experiments/native_mini_multihop"
LARGE_EXP = ROOT / "experiments/large_graph_small_infer_20261127"
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
GG_DIR = ROOT / "experiments/graphgate_main_table_20261129"
EXP_DIR = Path(__file__).resolve().parent

for p in (ROOT, ROOT / "reproduce", MH405_DIR, MULTIHOP_DIR, LARGE_EXP, PROTO_DIR, GG_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ["LLM_PROFILE"] = "qwen"
os.environ["EMBEDDING_PROFILE"] = "minilm"

from minirag import operate
from model_config import create_rag, validate_embedding_index
from run_experiment import LIHUA_QSET, indexed_edge_vote, load_qwen_config
from run_prototype import read_json, write_json
from run_multihop405_qwen3b import (
    run_one_covertrace_v3,
    run_one_native,
    run_one_prunerag,
)

# CRITICAL: Re-assert minilm AFTER importing run_experiment & run_multihop405_qwen3b (which set bge_m3 on import)
os.environ["LLM_PROFILE"] = "qwen"
os.environ["EMBEDDING_PROFILE"] = "minilm"

SUITE_INDEXES = {
    "lihua_small": ROOT / "LiHua-World-qwen3b-minilm",
    "lihua_large": ROOT / "LiHua-World-large-minilm",
    "mh405": ROOT / "experiments/native_mini_multihop/index_minilm",
}


def load_suite_items(suite: str) -> list[dict]:
    if suite in ("lihua_small", "lihua_large"):
        raw = json.loads(LIHUA_QSET.read_text(encoding="utf-8"))
        items = []
        if isinstance(raw, dict):
            keys = sorted(raw.keys(), key=lambda x: int(x) if str(x).isdigit() else str(x))
            for k in keys:
                it = raw[k]
                items.append(
                    {
                        "qid": str(k),
                        "question": it["question"],
                        "reference_answer": it["answer"],
                        "qtype": it.get("type", "unknown"),
                    }
                )
        else:
            for idx, it in enumerate(raw):
                items.append(
                    {
                        "qid": str(idx),
                        "question": it["question"],
                        "reference_answer": it["answer"],
                        "qtype": it.get("type", "unknown"),
                    }
                )
        return items
    elif suite == "mh405":
        import paired
        raw_q = paired.verify_dev("dev_queries.json")
        gold_map = {str(q["qid"]): q for q in paired.verify_dev("dev_evaluation.json")}
        return [
            {
                "qid": str(q["qid"]),
                "question": q["question"],
                "reference_answer": gold_map[str(q["qid"])]["answer"],
                "qtype": gold_map[str(q["qid"])].get("question_type", "unknown"),
            }
            for q in raw_q
        ]
    else:
        raise ValueError(f"Unknown suite: {suite}")


def setup_minilm_rag(index_dir: Path):
    os.environ["EMBEDDING_PROFILE"] = "minilm"
    validate_embedding_index(str(index_dir))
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
    return rag


def export_csv(out_dir: Path, items: list[dict], csv_path: Path):
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["query_id", "question_type", "question", "gold_answer", "model_answer"])
        for it in items:
            qf = out_dir / f"Q{it['qid']}.json"
            if not qf.exists():
                continue
            rec = read_json(qf)
            writer.writerow(
                [
                    it["qid"],
                    it["qtype"],
                    it["question"],
                    it["reference_answer"],
                    rec.get("answer", ""),
                ]
            )


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["lihua_small", "lihua_large", "mh405"], required=True)
    parser.add_argument("--arm", choices=["native", "prunerag", "covertrace"], required=True)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    os.environ["LLM_PROFILE"] = "qwen"
    os.environ["EMBEDDING_PROFILE"] = "minilm"

    index_dir = SUITE_INDEXES[args.suite]
    if not index_dir.exists():
        raise FileNotFoundError(f"MiniLM index not found: {index_dir}")

    base_url, model, api_key = load_qwen_config()
    items = load_suite_items(args.suite)
    if args.limit > 0:
        items = items[: args.limit]

    out_dir = EXP_DIR / args.suite / args.arm
    out_dir.mkdir(parents=True, exist_ok=True)

    rag = setup_minilm_rag(index_dir)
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
        f"[MINILM-{args.suite}-{args.arm}] index={index_dir.name} | emb=minilm(384) | model={model} "
        f"| total={len(items)} | done={done} | pending={len(pending)} | concurrency={args.concurrency}",
        flush=True,
    )

    async def _worker(idx, it, qf):
        nonlocal done
        qid = it["qid"]
        async with sem:
            print(
                f"[{args.suite}/{args.arm} START {idx}/{len(items)}] Q{qid} ({it['qtype']}): {it['question'][:80]}",
                flush=True,
            )
            if args.arm == "native":
                rec = await run_one_native(rag, qid, it["question"], base_url, model, api_key)
            elif args.arm == "prunerag":
                rec = await run_one_prunerag(rag, qid, it["question"], base_url, model, api_key)
            else:
                rec = await run_one_covertrace_v3(rag, qid, it["question"], base_url, model, api_key)
            rec["suite"] = args.suite
            rec["embedding"] = "minilm_384"
            rec["index"] = index_dir.name
            rec["reference_answer"] = it["reference_answer"]
            rec["question_type"] = it["qtype"]
            write_json(qf, rec)
            done += 1
            print(
                f"[{args.suite}/{args.arm} DONE {done}/{len(items)}] Q{qid} ({it['qtype']}) "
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

    records = [read_json(out_dir / f"Q{it['qid']}.json") for it in items if (out_dir / f"Q{it['qid']}.json").exists()]
    n = len(records)
    stats = {
        "suite": args.suite,
        "arm": args.arm,
        "index": index_dir.name,
        "embedding": "minilm_384",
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
    export_csv(out_dir, items, EXP_DIR / args.suite / f"{args.arm}.csv")
    print(f"\n=== {args.suite}/{args.arm} SUMMARY ===", flush=True)
    print(json.dumps(stats, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
