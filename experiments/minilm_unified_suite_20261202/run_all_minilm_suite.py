"""Master sequential orchestrator for the Unified MiniLM (all-MiniLM-L6-v2, 384-dim) Suite.

Stages (zero GPU contention, atomic per-query checkpoints, 100% resumable):
  1. LiHua Small MiniLM (637): Run PruneRAG-MiniRAG baseline (Native & CoverTrace already completed)
     + Unified Judge across all 3 arms.
  2. LiHua Large MiniLM (637): Run CoverTrace, PruneRAG, Native on LiHua-World-large-minilm
     + Unified Judge across all 3 arms.
  3. MultiHop-RAG 405 MiniLM (405): Run CoverTrace, PruneRAG, Native on index_minilm
     + Unified Judge across all 3 arms.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
EXP_DIR = Path(__file__).resolve().parent
STATUS_PATH = EXP_DIR / "status.json"


def write_status(stage: str, **extra):
    payload = {
        "stage": stage,
        "pid": os.getpid(),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        **extra,
    }
    tmp = STATUS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATUS_PATH)


def run_step(stage: str, cmd: list[str]):
    write_status(stage, cmd=" ".join(cmd))
    print(f"\n==================== STAGE: {stage} ====================", flush=True)
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--judge-model", default="agnes-3.0-flash")
    parser.add_argument("--skip-judge", action="store_true")
    args = parser.parse_args()

    py = sys.executable
    runner = str(EXP_DIR / "run_minilm_unified.py")
    evaluator = str(EXP_DIR / "eval_minilm_unified.py")

    # Stage 1: LiHua Small MiniLM — complete PruneRAG baseline, then judge all 3 arms
    run_step(
        "lihua_small_prunerag_minilm",
        [py, "-X", "utf8", "-u", runner, "--suite", "lihua_small", "--arm", "prunerag", "--concurrency", str(args.concurrency)],
    )
    if not args.skip_judge:
        run_step(
            "judge_lihua_small_minilm",
            [py, "-X", "utf8", "-u", evaluator, "--suite", "lihua_small", "--arms", "native,prunerag,covertrace", "--judge-model", args.judge_model],
        )

    # Stage 2: LiHua Large MiniLM — 3 arms + judge
    for arm in ("covertrace", "prunerag", "native"):
        run_step(
            f"lihua_large_{arm}_minilm",
            [py, "-X", "utf8", "-u", runner, "--suite", "lihua_large", "--arm", arm, "--concurrency", str(args.concurrency)],
        )
    if not args.skip_judge:
        run_step(
            "judge_lihua_large_minilm",
            [py, "-X", "utf8", "-u", evaluator, "--suite", "lihua_large", "--arms", "native,prunerag,covertrace", "--judge-model", args.judge_model],
        )

    # Stage 3: MultiHop-RAG 405 MiniLM — prioritize native first (covertrace already done), judge native vs covertrace, then finish prunerag
    for arm in ("covertrace", "native"):
        run_step(
            f"mh405_{arm}_minilm",
            [py, "-X", "utf8", "-u", runner, "--suite", "mh405", "--arm", arm, "--concurrency", str(args.concurrency)],
        )
    if not args.skip_judge:
        run_step(
            "judge_mh405_native_covertrace_minilm",
            [py, "-X", "utf8", "-u", evaluator, "--suite", "mh405", "--arms", "native,covertrace", "--judge-model", args.judge_model],
        )
    run_step(
        "mh405_prunerag_minilm",
        [py, "-X", "utf8", "-u", runner, "--suite", "mh405", "--arm", "prunerag", "--concurrency", str(args.concurrency)],
    )
    if not args.skip_judge:
        run_step(
            "judge_mh405_minilm",
            [py, "-X", "utf8", "-u", evaluator, "--suite", "mh405", "--arms", "native,prunerag,covertrace", "--judge-model", args.judge_model],
        )

    write_status("completed")
    print("\n=== ALL UNIFIED MINILM SUITE STAGES COMPLETED ===", flush=True)


if __name__ == "__main__":
    main()
