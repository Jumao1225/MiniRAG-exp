"""Full 637-query pipeline orchestrator for Large-Graph + Small-Infer (LiHua-World).

Order:
1. Native MiniRAG (qwen2.5-3b-instruct on LiHua-World-bge-m3, 637 queries)
2. Agnes-2.5-Flash Judge on Native MiniRAG (637 queries) -> summary_report_native_637.json
3. Unified Prune-MiniRAG v3 (qwen2.5-3b-instruct on LiHua-World-bge-m3, 637 queries)
4. Agnes-2.5-Flash Judge on Prune + Paired Comparison (637 queries) -> summary_report_both_637.json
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
LOG_DIR = EXP_DIR / "logs"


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


def run_step(name: str, cmd: list[str], log_file: Path):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    write_status(name, command=cmd, log=str(log_file))
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(f"\n=== START {name} @ {time.strftime('%Y-%m-%dT%H:%M:%S%z')} ===\n")
        fh.flush()
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=fh,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        write_status(name, child_pid=proc.pid, log=str(log_file))
        rc = proc.wait()
        fh.write(f"\n=== END {name} rc={rc} @ {time.strftime('%Y-%m-%dT%H:%M:%S%z')} ===\n")
        fh.flush()
    if rc != 0:
        write_status("failed", failed_stage=name, returncode=rc, log=str(log_file))
        raise SystemExit(rc)


def main():
    py = sys.executable
    steps = [
        (
            "native_qa_637",
            [py, "-X", "utf8", "-u", str(EXP_DIR / "run_experiment.py"), "--stage", "native", "--concurrency", "6", "--interval", "0.0"],
            LOG_DIR / "01_native_qa.log",
        ),
        (
            "judge_native_637",
            [py, "-X", "utf8", "-u", str(EXP_DIR / "eval_agnes_judge.py"), "--arm", "native", "--interval", "1.5"],
            LOG_DIR / "02_judge_native.log",
        ),
        (
            "prune_qa_637",
            [py, "-X", "utf8", "-u", str(EXP_DIR / "run_experiment.py"), "--stage", "prune", "--concurrency", "6", "--interval", "0.0"],
            LOG_DIR / "03_prune_qa.log",
        ),
        (
            "judge_both_637",
            [py, "-X", "utf8", "-u", str(EXP_DIR / "eval_agnes_judge.py"), "--arm", "both", "--interval", "1.5"],
            LOG_DIR / "04_judge_both.log",
        ),
    ]
    for name, cmd, log_file in steps:
        run_step(name, cmd, log_file)
    write_status("completed", summary=str(EXP_DIR / "summary_report_both_637.json"))


if __name__ == "__main__":
    main()
