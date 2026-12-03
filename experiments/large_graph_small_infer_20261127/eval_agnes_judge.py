"""Agnes-2.5-Flash unified rubric evaluation for Large-Graph + Small-Infer (637 LiHua-World queries).

Uses the exact JUDGE_SYSTEM rubric from eval_full637_metrics.py & eval_original637_fairness.py,
evaluates BOTH native_mini and unified_prune_mini, and computes exact paired McNemar p-values.
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(PROTO_DIR))

from eval_full637_metrics import build_ev_scope, judge_one as judge_prune_one
from eval_original637_fairness import exact_mcnemar_p, is_pos, judge_original_one
from eval_v2_metrics import summarize_deterministic
from evaluate_results import score
from run_prototype import load_api_config, read_json, write_json
from run_unified_prune_mini import ensure_reachable_opener

QUERY_SET_PATH = ROOT / "dataset/LiHua-World/qa/query_set.json"


def summarize_arm(qids, qset, records, judgments, label):
    n = len(qids)
    det_items = []
    for q in qids:
        em, f1, rl = score(records[q].get("answer", ""), qset[q]["answer"])
        det_items.append({"EM": em, "F1": f1, "ROUGE_L": rl, "answer": records[q].get("answer", "")})
    out = summarize_deterministic(label, det_items)
    if any("early_pruned" in records[q] for q in qids):
        out["early_pruned_rate"] = round(sum(1 for q in qids if records[q].get("early_pruned")) / n, 4)
        out["avg_RN"] = round(sum(records[q].get("retrieval_calls", 0) for q in qids) / n, 2)
    out["avg_latency_ms"] = round(sum(records[q].get("total_latency_ms", 0) for q in qids) / n, 1)

    for metric in (
        "task_correct",
        "fully_supported",
        "fully_supported_incl_faithful",
        "correct_and_supported",
        "correct_and_supported_incl_faithful",
    ):
        cnt = sum(1 for q in qids if is_pos(judgments[q], qset[q]["type"], metric))
        out[metric] = f"{cnt}/{n} ({cnt / n * 100:.2f}%)"
    out["task_counts"] = dict(Counter(judgments[q].get("task_verdict") for q in qids))
    out["support_counts"] = dict(Counter(judgments[q].get("support_verdict") for q in qids))
    return out


def paired_compare(qids, qset, native_j, prune_j):
    metrics = [
        "task_correct",
        "fully_supported",
        "fully_supported_incl_faithful",
        "correct_and_supported",
        "correct_and_supported_incl_faithful",
    ]
    out = {"n": len(qids)}
    for m in metrics:
        nc = pc = imp = deg = 0
        for q in qids:
            qt = qset[q]["type"]
            o = is_pos(native_j[q], qt, m)
            p = is_pos(prune_j[q], qt, m)
            nc += o
            pc += p
            if not o and p:
                imp += 1
            elif o and not p:
                deg += 1
        n = len(qids)
        out[m] = {
            "native_qwen3b": f"{nc}/{n} ({nc / n * 100:.2f}%)",
            "prune_qwen3b": f"{pc}/{n} ({pc / n * 100:.2f}%)",
            "diff_pp": round((pc - nc) / n * 100, 2),
            "improved": imp,
            "degraded": deg,
            "exact_mcnemar_p": round(exact_mcnemar_p(imp, deg), 6),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=("native", "prune", "both"), default="both")
    ap.add_argument("--interval", type=float, default=1.5)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    ensure_reachable_opener()
    base_url, model, api_key = load_api_config()
    qset = read_json(QUERY_SET_PATH)
    qids = sorted(qset.keys(), key=int)
    if args.limit > 0:
        qids = qids[: args.limit]

    native_records, native_j = {}, {}
    prune_records, prune_j = {}, {}

    if args.arm in ("native", "both"):
        ndir = EXP_DIR / "native_mini"
        jdir = EXP_DIR / "judge_native"
        jdir.mkdir(parents=True, exist_ok=True)
        for idx, q in enumerate(qids, 1):
            rec = read_json(ndir / f"Q{q}.json")
            native_records[q] = rec
            jf = jdir / f"Q{q}.json"
            jres = read_json(jf) if jf.exists() else None
            if jres is None or jres.get("task_verdict") == "error":
                jres = judge_original_one(base_url, model, api_key, rec, qset[q]["answer"], qset[q]["type"])
                jres["query_id"] = q
                jres["type"] = qset[q]["type"]
                write_json(jf, jres)
                print(f"[JUDGE NATIVE {idx}/{len(qids)}] Q{q} ({qset[q]['type']}): {jres.get('task_verdict')} / {jres.get('support_verdict')}", flush=True)
                if args.interval > 0:
                    time.sleep(args.interval)
            native_j[q] = jres

    if args.arm in ("prune", "both"):
        pdir = EXP_DIR / "unified_prune_mini"
        jdir = EXP_DIR / "judge_prune"
        jdir.mkdir(parents=True, exist_ok=True)
        for idx, q in enumerate(qids, 1):
            rec = read_json(pdir / f"Q{q}_prune_mini.json")
            prune_records[q] = rec
            jf = jdir / f"Q{q}.json"
            jres = read_json(jf) if jf.exists() else None
            if jres is None or jres.get("task_verdict") == "error":
                jres = judge_prune_one(base_url, model, api_key, rec, qset[q]["answer"], qset[q]["type"])
                jres["query_id"] = q
                jres["type"] = qset[q]["type"]
                write_json(jf, jres)
                print(f"[JUDGE PRUNE {idx}/{len(qids)}] Q{q} ({qset[q]['type']}): {jres.get('task_verdict')} / {jres.get('support_verdict')}", flush=True)
                if args.interval > 0:
                    time.sleep(args.interval)
            prune_j[q] = jres

    report = {
        "experiment": "large_graph_small_infer_20261127",
        "index": "LiHua-World-bge-m3 (agnes-2.5-flash + bge-m3)",
        "inference_model": "qwen2.5-3b-instruct",
        "judge_model": model,
        "n": len(qids),
    }
    by_type_qids = defaultdict(list)
    for q in qids:
        by_type_qids[qset[q]["type"]].append(q)

    if native_j:
        report["native_mini"] = {
            "overall": summarize_arm(qids, qset, native_records, native_j, "Native MiniRAG (Qwen3B on Large Graph)"),
            "by_type": {
                t: summarize_arm(by_type_qids[t], qset, native_records, native_j, f"Native {t}")
                for t in ("Single", "Multi", "Null")
                if by_type_qids[t]
            },
        }
    if prune_j:
        report["unified_prune_mini"] = {
            "overall": summarize_arm(qids, qset, prune_records, prune_j, "Unified Prune-MiniRAG v3 (Qwen3B on Large Graph)"),
            "by_type": {
                t: summarize_arm(by_type_qids[t], qset, prune_records, prune_j, f"Prune {t}")
                for t in ("Single", "Multi", "Null")
                if by_type_qids[t]
            },
        }
    if native_j and prune_j:
        report["paired_comparison"] = {
            "overall": paired_compare(qids, qset, native_j, prune_j),
            "by_type": {
                t: paired_compare(by_type_qids[t], qset, native_j, prune_j)
                for t in ("Single", "Multi", "Null")
                if by_type_qids[t]
            },
        }

    out_path = EXP_DIR / f"summary_report_{args.arm}_{len(qids)}.json"
    write_json(out_path, report)
    print("\n=== SUMMARY REPORT ===", flush=True)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
