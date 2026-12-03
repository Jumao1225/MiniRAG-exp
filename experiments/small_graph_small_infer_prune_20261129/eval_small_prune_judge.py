"""Agnes-2.5-Flash strict 3D JUDGE_SYSTEM evaluation for Small-Graph + Small-Infer Prune-MiniRAG (637 LiHua-World queries).

Uses the exact JUDGE_SYSTEM rubric and judge_prune_one from eval_full637_metrics.py & eval_agnes_judge.py,
supports per-query checkpointing in judge_prune/Q{q}.json, and outputs summary_report_prune_637.json
(including paired McNemar comparison against Large-Graph + Small-Infer Prune-MiniRAG).
"""

import argparse
from collections import Counter, defaultdict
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
from eval_full637_metrics import judge_one as judge_prune_one
from run_prototype import load_api_config, read_json, write_json
from run_unified_prune_mini import ensure_reachable_opener

QUERY_SET_PATH = ROOT / "dataset/LiHua-World/qa/query_set.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    ensure_reachable_opener()
    base_url, model, api_key = load_api_config()
    qset = read_json(QUERY_SET_PATH)
    qids = sorted(qset.keys(), key=int)
    if args.limit > 0:
        qids = qids[: args.limit]

    pdir = EXP_DIR / "unified_prune_mini"
    jdir = EXP_DIR / "judge_prune"
    jdir.mkdir(parents=True, exist_ok=True)

    prune_records, prune_j = {}, {}
    done_before = 0
    for idx, q in enumerate(qids, 1):
        rec = read_json(pdir / f"Q{q}_prune_mini.json")
        prune_records[q] = rec
        jf = jdir / f"Q{q}.json"
        jres = read_json(jf) if jf.exists() else None
        if jres is not None and jres.get("task_verdict") != "error":
            done_before += 1
        else:
            jres = judge_prune_one(base_url, model, api_key, rec, qset[q]["answer"], qset[q]["type"])
            jres["query_id"] = q
            jres["type"] = qset[q]["type"]
            write_json(jf, jres)
            print(
                f"[JUDGE SG-PRUNE {idx}/{len(qids)}] Q{q} ({qset[q]['type']}): "
                f"{jres.get('task_verdict')} / {jres.get('support_verdict')}",
                flush=True,
            )
            if args.interval > 0:
                time.sleep(args.interval)
        prune_j[q] = jres

    print(f"Completed {len(qids)} queries (resumed={done_before}, new={len(qids) - done_before})", flush=True)

    by_type_qids = defaultdict(list)
    for q in qids:
        by_type_qids[qset[q]["type"]].append(q)

    report = {
        "experiment": "small_graph_small_infer_prune_20261129",
        "index": "LiHua-World-qwen3b-minilm (qwen2.5-3b-instruct + all-MiniLM-L6-v2)",
        "inference_model": "qwen2.5-3b-instruct",
        "judge_model": model,
        "n": len(qids),
        "unified_prune_mini": {
            "overall": summarize_arm(
                qids, qset, prune_records, prune_j, "Unified Prune-MiniRAG v3 (Qwen3B on Small MiniLM Graph)"
            ),
            "by_type": {
                t: summarize_arm(by_type_qids[t], qset, prune_records, prune_j, f"SG Prune {t}")
                for t in ("Single", "Multi", "Null")
                if by_type_qids[t]
            },
        },
    }

    # Optional paired comparison against Large-Graph + Small-Infer Prune & Native if available
    lg_prune_dir = LG_DIR / "judge_prune"
    if lg_prune_dir.exists() and all((lg_prune_dir / f"Q{q}.json").exists() for q in qids):
        lg_prune_j = {q: read_json(lg_prune_dir / f"Q{q}.json") for q in qids}
        report["paired_vs_lg_prune"] = {
            "note": "native_qwen3b field = LG+SI+Prune, prune_qwen3b field = SG+SI+Prune",
            "overall": paired_compare(qids, qset, lg_prune_j, prune_j),
            "by_type": {
                t: paired_compare(by_type_qids[t], qset, lg_prune_j, prune_j)
                for t in ("Single", "Multi", "Null")
                if by_type_qids[t]
            },
        }

    out_path = EXP_DIR / f"summary_report_prune_{len(qids)}.json"
    write_json(out_path, report)
    print("\n=== SUMMARY REPORT ===", flush=True)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
