"""All-Small-Model Native MiniRAG baseline (LiHua-World-qwen3b-minilm + qwen2.5-3b-instruct, 637 queries)
with saved retrieved contexts + Agnes-2.5-Flash strict 3D JUDGE_SYSTEM evaluation
and exact paired McNemar comparison against SG(MiniLM)+SI+Prune-v3.
"""

import argparse
import asyncio
from collections import defaultdict
import csv
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
LARGE_EXP = ROOT / "experiments/large_graph_small_infer_20261127"
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(PROTO_DIR))
sys.path.insert(0, str(LARGE_EXP))
sys.path.insert(0, str(EXP_DIR))

os.environ["LLM_PROFILE"] = "qwen"
os.environ["EMBEDDING_PROFILE"] = "minilm"

from eval_agnes_judge import paired_compare, summarize_arm
from eval_original637_fairness import judge_original_one
from run_experiment import (
    LIHUA_QSET,
    load_qwen_config,
    read_json,
    run_one_native,
    write_json,
)
from run_prototype import load_api_config
from run_small_prune_637 import setup_small_rag
from run_unified_prune_mini import ensure_reachable_opener

# Re-assert minilm after importing run_experiment
os.environ["LLM_PROFILE"] = "qwen"
os.environ["EMBEDDING_PROFILE"] = "minilm"


async def run_native_all(qids, qset, out_dir: Path, concurrency: int):
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [q for q in qids if not (out_dir / f"Q{q}.json").exists()]
    print(f"[SG-NATIVE] total={len(qids)}, resumed={len(qids) - len(todo)}, todo={len(todo)}", flush=True)
    if not todo:
        return
    base_url, model, api_key = load_qwen_config()
    rag = setup_small_rag()
    sem = asyncio.Semaphore(concurrency)
    done = len(qids) - len(todo)
    lock = asyncio.Lock()

    async def worker(q: str):
        nonlocal done
        async with sem:
            rec = await run_one_native(rag, q, qset[q]["question"], base_url, model, api_key, interval=0.0)
            rec["method"] = "native_mini_qwen3b_on_small_minilm_graph"
            write_json(out_dir / f"Q{q}.json", rec)
            async with lock:
                done += 1
                if done % 10 == 0 or done == len(qids) or len(todo) <= 5:
                    print(
                        f"[SG-NATIVE {done}/{len(qids)}] Q{q} ({qset[q]['type']}): "
                        f"ctx={len(rec.get('context', ''))} chars, lat={rec['total_latency_ms']}ms",
                        flush=True,
                    )

    await asyncio.gather(*(worker(q) for q in todo))


def export_csv(qids, qset, ndir: Path, out_csv: Path):
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Question", "Gold Answer", "minirag"])
        for q in qids:
            rec = read_json(ndir / f"Q{q}.json")
            ans = (rec.get("answer") or "").replace("\n", " ").replace("\r", " ").strip()
            w.writerow([qset[q]["question"], qset[q]["answer"], ans])
    print(f"Exported {out_csv} ({len(qids)} rows)", flush=True)


def run_judge_and_compare(qids, qset, ndir: Path, jdir: Path, interval: float):
    ensure_reachable_opener()
    base_url, model, api_key = load_api_config()
    jdir.mkdir(parents=True, exist_ok=True)

    native_records, native_j = {}, {}
    resumed = 0
    for idx, q in enumerate(qids, 1):
        rec = read_json(ndir / f"Q{q}.json")
        native_records[q] = rec
        jf = jdir / f"Q{q}.json"
        jres = read_json(jf) if jf.exists() else None
        if jres is not None and jres.get("task_verdict") != "error":
            resumed += 1
        else:
            jres = judge_original_one(base_url, model, api_key, rec, qset[q]["answer"], qset[q]["type"])
            jres["query_id"] = q
            jres["type"] = qset[q]["type"]
            write_json(jf, jres)
            print(
                f"[JUDGE SG-NATIVE {idx}/{len(qids)}] Q{q} ({qset[q]['type']}): "
                f"{jres.get('task_verdict')} / {jres.get('support_verdict')}",
                flush=True,
            )
            if interval > 0:
                time.sleep(interval)
        native_j[q] = jres

    print(f"[JUDGE SG-NATIVE] done={len(qids)} (resumed={resumed})", flush=True)

    by_type = defaultdict(list)
    for q in qids:
        by_type[qset[q]["type"]].append(q)

    report = {
        "experiment": "small_graph_small_infer_prune_20261129",
        "index": "LiHua-World-qwen3b-minilm (qwen2.5-3b-instruct + all-MiniLM-L6-v2)",
        "inference_model": "qwen2.5-3b-instruct",
        "judge_model": model,
        "n": len(qids),
        "native_mini": {
            "overall": summarize_arm(
                qids, qset, native_records, native_j, "Native MiniRAG (Qwen3B on Small MiniLM Graph)"
            ),
            "by_type": {
                t: summarize_arm(by_type[t], qset, native_records, native_j, f"SG Native {t}")
                for t in ("Single", "Multi", "Null")
                if by_type[t]
            },
        },
    }

    pdir = EXP_DIR / "unified_prune_mini"
    pjdir = EXP_DIR / "judge_prune"
    if pjdir.exists() and all((pjdir / f"Q{q}.json").exists() for q in qids):
        prune_records = {q: read_json(pdir / f"Q{q}_prune_mini.json") for q in qids}
        prune_j = {q: read_json(pjdir / f"Q{q}.json") for q in qids}
        report["unified_prune_mini"] = {
            "overall": summarize_arm(
                qids, qset, prune_records, prune_j, "Unified Prune-MiniRAG v3 (Qwen3B on Small MiniLM Graph)"
            ),
            "by_type": {
                t: summarize_arm(by_type[t], qset, prune_records, prune_j, f"SG Prune {t}")
                for t in ("Single", "Multi", "Null")
                if by_type[t]
            },
        }
        report["paired_comparison"] = {
            "overall": paired_compare(qids, qset, native_j, prune_j),
            "by_type": {
                t: paired_compare(by_type[t], qset, native_j, prune_j)
                for t in ("Single", "Multi", "Null")
                if by_type[t]
            },
        }

    out_path = EXP_DIR / f"summary_report_both_{len(qids)}.json"
    write_json(out_path, report)
    print("\n=== SG+SI BOTH SUMMARY REPORT ===", flush=True)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    qset = read_json(LIHUA_QSET)
    qids = sorted(qset.keys(), key=int)
    if args.limit > 0:
        qids = qids[: args.limit]

    ndir = EXP_DIR / "native_mini"
    jdir = EXP_DIR / "judge_native"
    asyncio.run(run_native_all(qids, qset, ndir, args.concurrency))
    if len(qids) == 637:
        export_csv(qids, qset, ndir, EXP_DIR / "small_native_minilm_lihua637.csv")
    run_judge_and_compare(qids, qset, ndir, jdir, args.interval)


if __name__ == "__main__":
    main()
