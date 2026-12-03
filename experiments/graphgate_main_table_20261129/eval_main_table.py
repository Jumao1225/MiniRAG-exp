"""Unified Main-Table Evaluator (Agnes-2.5-Flash JUDGE_SYSTEM + Paired McNemar Comparison).

Evaluates any arm directory (e.g., prunerag_mini_large, graphgate_v4_large) under
experiments/graphgate_main_table_20261129/ using the exact JUDGE_SYSTEM rubric from
eval_full637_metrics.py & eval_agnes_judge.py, and computes paired McNemar p-values
against Large-Graph + Small-Infer Native MiniRAG and Unified Prune-MiniRAG v3.
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
LG_DIR = ROOT / "experiments/large_graph_small_infer_20261127"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(PROTO_DIR))
sys.path.insert(0, str(LG_DIR))

from eval_agnes_judge import paired_compare, summarize_arm
from eval_full637_metrics import judge_one
from run_prototype import load_api_config, read_json, write_json
from run_unified_prune_mini import ensure_reachable_opener

QUERY_SET_PATH = ROOT / "dataset/LiHua-World/qa/query_set.json"


def main():
    ap = argparse.ArgumentParser(description="Main-table Agnes-2.5-Flash evaluator")
    ap.add_argument("--arm-dir", required=True, help="Subdirectory under experiments/graphgate_main_table_20261129/")
    ap.add_argument("--label", default="", help="Display label for summary report")
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--qids", default="", help="Comma-separated qids; empty = all present in arm-dir")
    args = ap.parse_args()

    ensure_reachable_opener()
    base_url, model, api_key = load_api_config()
    qset = read_json(QUERY_SET_PATH)

    arm_path = EXP_DIR / args.arm_dir
    if args.qids.strip():
        qids = [x.strip() for x in args.qids.split(",") if x.strip()]
    else:
        qids = sorted(
            [p.stem[1:] for p in arm_path.glob("Q*.json") if p.stem[1:].isdigit()],
            key=int,
        )

    jdir = EXP_DIR / f"judge_{args.arm_dir}"
    jdir.mkdir(parents=True, exist_ok=True)

    records, judgments = {}, {}
    done_before = 0
    for idx, q in enumerate(qids, 1):
        rec = read_json(arm_path / f"Q{q}.json")
        records[q] = rec
        jf = jdir / f"Q{q}.json"
        jres = read_json(jf) if jf.exists() else None
        if jres is not None and jres.get("task_verdict") != "error":
            done_before += 1
        else:
            jres = judge_one(base_url, model, api_key, rec, qset[q]["answer"], qset[q]["type"])
            jres["query_id"] = q
            jres["type"] = qset[q]["type"]
            write_json(jf, jres)
            print(
                f"[JUDGE {args.arm_dir} {idx}/{len(qids)}] Q{q} ({qset[q]['type']}): "
                f"{jres.get('task_verdict')} / {jres.get('support_verdict')}",
                flush=True,
            )
            if args.interval > 0:
                time.sleep(args.interval)
        judgments[q] = jres

    by_type = defaultdict(list)
    for q in qids:
        by_type[qset[q]["type"]].append(q)

    label = args.label or args.arm_dir
    report = {
        "arm_dir": args.arm_dir,
        "label": label,
        "judge_model": model,
        "n": len(qids),
        "overall": summarize_arm(qids, qset, records, judgments, label),
        "by_type": {
            t: summarize_arm(by_type[t], qset, records, judgments, f"{label} {t}")
            for t in ("Single", "Multi", "Null")
            if by_type[t]
        },
    }

    # Optional paired comparisons against Native MiniRAG and Unified Prune-MiniRAG v3 (Large Graph + Qwen3B)
    for ref_name, ref_dir in (
        ("vs_native_mini_lg_qwen3b", LG_DIR / "judge_native"),
        ("vs_prune_v3_lg_qwen3b", LG_DIR / "judge_prune"),
    ):
        if ref_dir.exists() and all((ref_dir / f"Q{q}.json").exists() for q in qids):
            ref_j = {q: read_json(ref_dir / f"Q{q}.json") for q in qids}
            report[ref_name] = {
                "overall": paired_compare(qids, qset, ref_j, judgments),
                "by_type": {
                    t: paired_compare(by_type[t], qset, ref_j, judgments)
                    for t in ("Single", "Multi", "Null")
                    if by_type[t]
                },
            }

    out_path = EXP_DIR / f"summary_{args.arm_dir}_{len(qids)}.json"
    write_json(out_path, report)
    print(f"\nSaved evaluation report to {out_path}", flush=True)
    print(json.dumps(report["overall"], ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
