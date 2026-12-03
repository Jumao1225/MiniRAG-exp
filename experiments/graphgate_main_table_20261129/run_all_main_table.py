"""Sequential orchestrator for Main-Table 637-Query Experiments (Large-Graph + Qwen2.5-3B).

Runs cleanly without GPU contention:
1. GraphGate-RAG v4 (637 queries, LiHua-World-bge-m3, concurrency=6)
2. PruneRAG-MiniRAG Direct Baseline (637 queries, LiHua-World-bge-m3, concurrency=6)
3. Agnes-2.5-Flash JUDGE_SYSTEM evaluation (with paired McNemar vs Native MiniRAG & Prune v3)
4. Agnes-2.5-Flash 1/0/-1 ACC evaluation for both arms.

Every stage has atomic per-query checkpointing and is 100% resumable.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
EXP_DIR = Path(__file__).resolve().parent
LG_DIR = ROOT / "experiments/large_graph_small_infer_20261127"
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

    run_step(
        "graphgate_v4_large_637",
        [
            py, "-X", "utf8", "-u",
            str(EXP_DIR / "run_graphgate_v4.py"),
            "--index", "large",
            "--out-subdir", "graphgate_v4_large",
            "--concurrency", "2",
        ],
    )

    run_step(
        "prunerag_mini_large_637",
        [
            py, "-X", "utf8", "-u",
            str(EXP_DIR / "run_prunerag_mini_baseline.py"),
            "--index", "large",
            "--out-subdir", "prunerag_mini_large",
            "--concurrency", "2",
        ],
    )

    run_step(
        "judge_graphgate_v4_large_637",
        [
            py, "-X", "utf8", "-u",
            str(EXP_DIR / "eval_main_table.py"),
            "--arm-dir", "graphgate_v4_large",
            "--label", "GraphGate-RAG v4 (Qwen3B on Large Graph)",
            "--interval", "1.2",
        ],
    )

    run_step(
        "judge_prunerag_mini_large_637",
        [
            py, "-X", "utf8", "-u",
            str(EXP_DIR / "eval_main_table.py"),
            "--arm-dir", "prunerag_mini_large",
            "--label", "PruneRAG-MiniRAG Baseline (Qwen3B on Large Graph)",
            "--interval", "1.2",
        ],
    )

    acc_script = str(LG_DIR / "eval_acc_101.py")
    run_step(
        "acc_graphgate_v4_large_637",
        [
            py, "-X", "utf8", "-u", acc_script,
            "--input", str(EXP_DIR / "graphgate_v4_large.csv"),
            "--output", str(EXP_DIR / "graphgate_v4_large.semantic.jsonl"),
            "--interval", "1.5",
        ],
    )

    run_step(
        "acc_prunerag_mini_large_637",
        [
            py, "-X", "utf8", "-u", acc_script,
            "--input", str(EXP_DIR / "prunerag_mini_large.csv"),
            "--output", str(EXP_DIR / "prunerag_mini_large.semantic.jsonl"),
            "--interval", "1.5",
        ],
    )

    write_status("completed")
    print("\n=== ALL MAIN-TABLE STAGES COMPLETED ===", flush=True)


if __name__ == "__main__":
    main()
