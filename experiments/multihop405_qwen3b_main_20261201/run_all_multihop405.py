"""Sequential orchestrator for MultiHop-RAG 405 Qwen2.5-3B Main-Table Suite.

Stages (zero GPU contention, full per-query checkpointing):
1. CoverTrace-RAG (Unified v3) on MultiHop-RAG 405 (Qwen2.5-3B, concurrency=2)
2. PruneRAG-MiniRAG Direct Baseline on MultiHop-RAG 405 (Qwen2.5-3B, concurrency=2)
3. Native MiniRAG on MultiHop-RAG 405 (Qwen2.5-3B, concurrency=2)
4. Agnes-2.5-Flash unified paired judging + McNemar tests across all 3 arms.
"""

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
    py = sys.executable
    runner = str(EXP_DIR / "run_multihop405_qwen3b.py")
    evaluator = str(EXP_DIR / "eval_multihop405_qwen3b.py")

    for arm in ("covertrace", "prunerag", "native"):
        run_step(
            f"mh405_{arm}_qwen3b",
            [py, "-X", "utf8", "-u", runner, "--arm", arm, "--concurrency", "2"],
        )

    run_step(
        "mh405_judge_all_3_arms",
        [
            py, "-X", "utf8", "-u", evaluator,
            "--arms", "native,prunerag,covertrace",
            "--judge-model", "agnes-3.0-flash",
            "--interval", "1.0",
        ],
    )

    acc_eval = str(EXP_DIR / "eval_mh405_acc101.py")
    run_step(
        "mh405_acc101_all_3_arms",
        [
            py, "-X", "utf8", "-u", acc_eval,
            "--arms", "covertrace,prunerag,native",
            "--judge-model", "agnes-3.0-flash",
            "--interval", "1.0",
        ],
    )

    write_status("completed")
    print("\n=== ALL MULTIHOP-405 QWEN3B STAGES COMPLETED ===", flush=True)


if __name__ == "__main__":
    main()
