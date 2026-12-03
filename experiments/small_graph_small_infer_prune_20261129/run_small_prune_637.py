"""All-Small-Model (LiHua-World-qwen3b-minilm + qwen2.5-3b-instruct) Unified Prune-MiniRAG v3 (637 queries)
+ Agnes-2.5-Flash 1/0/-1 ACC evaluation for BOTH large-graph Prune and small-graph Prune.

Waits cleanly for large_graph_small_infer_20261127/unified_prune_mini to finish all 637 queries
so LM Studio local GPU is never contended, then runs 6-concurrency Unified Prune-MiniRAG v3 on
LiHua-World-qwen3b-minilm (MiniLM 384d, Qwen3B-constructed graph), exports CSVs, and runs
Agnes-2.5-Flash 1/0/-1 ACC evaluation.
"""

import argparse
import asyncio
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
LARGE_EXP = ROOT / "experiments/large_graph_small_infer_20261127"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(LARGE_EXP))

os.environ["LLM_PROFILE"] = "qwen"
os.environ["EMBEDDING_PROFILE"] = "minilm"

from minirag import operate
from model_config import create_rag
from run_experiment import (
    LIHUA_QSET,
    indexed_edge_vote,
    load_qwen_config,
    read_json,
    run_one_prune,
    write_json,
)

# Re-assert minilm AFTER importing run_experiment (which sets EMBEDDING_PROFILE=bge_m3 at module import)
os.environ["LLM_PROFILE"] = "qwen"
os.environ["EMBEDDING_PROFILE"] = "minilm"

SMALL_INDEX = ROOT / "LiHua-World-qwen3b-minilm"
STATUS_PATH = EXP_DIR / "status.json"


def write_status(stage: str, **extra):
    payload = {
        "stage": stage,
        "pid": os.getpid(),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        **extra,
    }
    EXP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATUS_PATH)


def export_prune_csv(prune_dir: Path, out_csv: Path):
    qset = read_json(LIHUA_QSET)
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Question", "Gold Answer", "minirag"])
        for qid in sorted(qset.keys(), key=int):
            rec = read_json(prune_dir / f"Q{qid}_prune_mini.json")
            ans = (rec.get("answer") or "").replace("\n", " ").replace("\r", " ").strip()
            w.writerow([qset[qid]["question"], qset[qid]["answer"], ans])
    print(f"Exported {out_csv} ({len(qset)} rows)", flush=True)


def setup_small_rag():
    torch.set_num_threads(4)
    with patch("minirag.minirag.set_logger"):
        rag = create_rag(str(SMALL_INDEX))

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


async def run_small_prune(concurrency: int = 6):
    # 1. Wait for large-graph Prune to finish all 637 queries so LM Studio is free
    large_prune_dir = LARGE_EXP / "unified_prune_mini"
    while True:
        done_large = len(list(large_prune_dir.glob("Q*_prune_mini.json")))
        if done_large >= 637:
            break
        write_status("waiting_for_large_prune", large_prune_done=done_large)
        print(f"[WAIT] large_graph unified_prune_mini at {done_large}/637; sleeping 60s...", flush=True)
        await asyncio.sleep(60)

    # Export large-graph Prune CSV right away
    large_csv = LARGE_EXP / "unified_prune_mini_lihua637.csv"
    if not large_csv.exists():
        export_prune_csv(large_prune_dir, large_csv)

    # 2. Run All-Small Unified Prune-MiniRAG v3 (637 queries)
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
    prune_dir = EXP_DIR / "unified_prune_mini"
    prune_dir.mkdir(parents=True, exist_ok=True)
    write_status("small_prune_qa_637", index=SMALL_INDEX.name, concurrency=concurrency)
    print(f"Starting All-Small Unified Prune-MiniRAG v3 | Index={SMALL_INDEX.name} | Model={model} | Concurrency={concurrency}", flush=True)

    rag = setup_small_rag()
    sem = asyncio.Semaphore(max(1, concurrency))
    pending = []
    done = 0
    for idx, item in enumerate(items, 1):
        qfile = prune_dir / f"Q{item['qid']}_prune_mini.json"
        if qfile.exists():
            done += 1
        else:
            pending.append((idx, item, qfile))
    print(f"[SMALL PRUNE] already_done={done}/{len(items)}, pending={len(pending)}", flush=True)

    async def _worker(idx, item, qfile):
        nonlocal done
        qid = item["qid"]
        async with sem:
            print(f"[SMALL PRUNE START {idx}/{len(items)}] Q{qid} ({item['qtype']}): {item['question'][:85]}", flush=True)
            rec = await run_one_prune(rag, qid, item["question"], base_url, model, api_key, interval=0.0)
            rec["method"] = "unified_prune_mini_v3_qwen3b_on_small_minilm_graph"
            rec["reference_answer"] = item["reference_answer"]
            rec["type"] = item["qtype"]
            write_json(qfile, rec)
            done += 1
            print(
                f"[SMALL PRUNE DONE {done}/{len(items)}] Q{qid} | early_pruned={rec['early_pruned']} "
                f"| RN={rec['retrieval_calls']} | lat={rec['total_latency_ms']}ms | conf={rec['root_token_confidence']}",
                flush=True,
            )

    orig_edge_vote = operate.edge_vote_path
    operate.edge_vote_path = indexed_edge_vote
    try:
        if pending:
            await asyncio.gather(*(_worker(idx, item, qfile) for idx, item, qfile in pending))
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
    print(f"\n=== SMALL PRUNE STAGE COMPLETE ({n}/{len(items)}) ===", flush=True)
    print(json.dumps(stats, indent=2), flush=True)

    # 3. Export CSV and run Agnes-2.5-Flash 1/0/-1 ACC for BOTH large-graph Prune and small-graph Prune
    small_csv = EXP_DIR / "small_prune_minilm_lihua637.csv"
    export_prune_csv(prune_dir, small_csv)

    py = sys.executable
    acc_script = str(LARGE_EXP / "eval_acc_101.py")

    write_status("acc_large_prune_637")
    subprocess.run(
        [
            py, "-X", "utf8", "-u", acc_script,
            "--input", str(large_csv),
            "--output", str(LARGE_EXP / "unified_prune_mini_lihua637.semantic.jsonl"),
            "--interval", "1.5",
        ],
        cwd=str(ROOT),
        check=True,
    )

    write_status("acc_small_prune_637")
    subprocess.run(
        [
            py, "-X", "utf8", "-u", acc_script,
            "--input", str(small_csv),
            "--output", str(EXP_DIR / "small_prune_minilm_lihua637.semantic.jsonl"),
            "--interval", "1.5",
        ],
        cwd=str(ROOT),
        check=True,
    )

    write_status("completed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=6)
    args = ap.parse_args()
    asyncio.run(run_small_prune(concurrency=args.concurrency))
