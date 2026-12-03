"""Unified Paired Judge & Summary Generator for MiniLM Unified Suite (2026-12-02).

Evaluates any suite (lihua_small, lihua_large, mh405) using a single consistent judge model
(default: agnes-2.5-flash) and paired.JUDGE rubric, with atomic per-query JSON checkpoints
and exact McNemar paired significance tests across native, prunerag, and covertrace.
"""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
MULTIHOP_DIR = ROOT / "experiments/native_mini_multihop"
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
MH405_DIR = ROOT / "experiments/multihop405_qwen3b_main_20261201"
SMALL_EXP = ROOT / "experiments/small_graph_small_infer_prune_20261129"
EXP_DIR = Path(__file__).resolve().parent

for p in (ROOT, ROOT / "reproduce", MULTIHOP_DIR, PROTO_DIR, MH405_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from eval_multihop405_qwen3b import exact_mcnemar_p, judge_one
from run_minilm_unified import load_suite_items
from run_prototype import load_api_config, read_json, write_json
from run_unified_prune_mini import ensure_reachable_opener


def resolve_arm_dir(suite: str, arm: str) -> Path:
    local = EXP_DIR / suite / arm
    if local.exists() and any(local.glob("Q*.json")):
        return local
    # Reuse already-completed LiHua Small MiniLM native & covertrace runs
    if suite == "lihua_small":
        if arm == "native":
            return SMALL_EXP / "native_mini"
        if arm == "covertrace":
            return SMALL_EXP / "unified_prune_mini"
    return local


def summarize_arm(records: list[dict], judgments: dict[str, dict]) -> dict:
    def _agg(rows):
        n = len(rows)
        if n == 0:
            return {"n": 0}
        c = sum(1 for _, j in rows if j.get("correct"))
        s = sum(1 for _, j in rows if j.get("supported"))
        cs = sum(1 for _, j in rows if j.get("correct") and j.get("supported"))
        return {
            "n": n,
            "correct": f"{c}/{n} ({100.0 * c / n:.2f}%)",
            "supported": f"{s}/{n} ({100.0 * s / n:.2f}%)",
            "correct_and_supported": f"{cs}/{n} ({100.0 * cs / n:.2f}%)",
            "avg_RN": round(sum(r.get("retrieval_calls", 1) for r, _ in rows) / n, 2),
            "avg_llm_calls": round(sum(r.get("llm_calls", 0) for r, _ in rows) / n, 2),
            "avg_prompt_tokens": round(sum((r.get("usage") or {}).get("prompt_tokens", 0) for r, _ in rows) / n, 1),
            "avg_completion_tokens": round(sum((r.get("usage") or {}).get("completion_tokens", 0) for r, _ in rows) / n, 1),
            "avg_latency_ms": round(sum(r.get("total_latency_ms", 0) for r, _ in rows) / n, 1),
        }

    paired_rows = []
    by_type = defaultdict(list)
    for r in records:
        qid = str(r.get("query_id"))
        j = judgments.get(qid)
        if not j or "error" in j:
            continue
        qtype = str(r.get("question_type") or r.get("type") or j.get("question_type") or "unknown")
        paired_rows.append((r, j))
        by_type[qtype].append((r, j))

    return {
        "overall": _agg(paired_rows),
        "by_type": {k: _agg(v) for k, v in sorted(by_type.items())},
    }


def paired_compare(ref_j: dict[str, dict], cand_j: dict[str, dict]) -> dict:
    common = [q for q in ref_j if q in cand_j and "error" not in ref_j[q] and "error" not in cand_j[q]]
    n = len(common)
    if n == 0:
        return {"paired_n": 0}

    def _pair(fn):
        r_ok = sum(1 for q in common if fn(ref_j[q]))
        c_ok = sum(1 for q in common if fn(cand_j[q]))
        b = sum(1 for q in common if (not fn(ref_j[q])) and fn(cand_j[q]))
        c = sum(1 for q in common if fn(ref_j[q]) and (not fn(cand_j[q])))
        return {
            "ref": f"{r_ok}/{n} ({100.0 * r_ok / n:.2f}%)",
            "cand": f"{c_ok}/{n} ({100.0 * c_ok / n:.2f}%)",
            "diff_pp": round(100.0 * (c_ok - r_ok) / n, 2),
            "improved": b,
            "degraded": c,
            "mcnemar_p": round(exact_mcnemar_p(b, c), 6),
        }

    return {
        "paired_n": n,
        "correct": _pair(lambda j: bool(j.get("correct"))),
        "correct_and_supported": _pair(lambda j: bool(j.get("correct") and j.get("supported"))),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["lihua_small", "lihua_large", "mh405"], required=True)
    parser.add_argument("--arms", default="native,prunerag,covertrace")
    parser.add_argument("--judge-model", default="agnes-3.0-flash")
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()

    ensure_reachable_opener()
    base_url, _, api_key = load_api_config()
    items = load_suite_items(args.suite)
    ref_map = {it["qid"]: it for it in items}
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]

    suite_dir = EXP_DIR / args.suite
    suite_dir.mkdir(parents=True, exist_ok=True)

    all_judgments = {}
    summary = {"suite": args.suite, "embedding": "minilm_384", "judge_model": args.judge_model, "arms": {}, "paired": {}}

    for arm in arms:
        arm_dir = resolve_arm_dir(args.suite, arm)
        if not arm_dir.exists():
            print(f"[SKIP] {args.suite}/{arm}: dir not found ({arm_dir})", flush=True)
            continue
        judge_dir = suite_dir / f"judge_{arm}"
        judge_dir.mkdir(parents=True, exist_ok=True)

        records = []
        judgments = {}
        for it in items:
            qid = it["qid"]
            qf = arm_dir / f"Q{qid}.json"
            if not qf.exists():
                alt = arm_dir / f"Q{qid}_prune_mini.json"
                if alt.exists():
                    qf = alt
                else:
                    continue
            rec = read_json(qf)
            rec.setdefault("query_id", qid)
            rec.setdefault("question", it["question"])
            rec.setdefault("question_type", it["qtype"])
            records.append(rec)

            jf = judge_dir / f"Q{qid}.json"
            if jf.exists():
                j = read_json(jf)
                if "error" not in j:
                    judgments[qid] = j
                    continue

            j = judge_one(base_url, args.judge_model, api_key, rec, it["reference_answer"])
            write_json(jf, j)
            judgments[qid] = j
            print(
                f"[JUDGE {args.suite}/{arm}] Q{qid} ({it['qtype']}) "
                f"correct={j.get('correct')} supported={j.get('supported')}",
                flush=True,
            )
            if args.interval > 0:
                time.sleep(args.interval)

        all_judgments[arm] = judgments
        summary["arms"][arm] = summarize_arm(records, judgments)
        print(f"\n=== {args.suite}/{arm} ({len(records)} records) ===", flush=True)
        print(json.dumps(summary["arms"][arm]["overall"], indent=2), flush=True)

    if "covertrace" in all_judgments and "prunerag" in all_judgments:
        summary["paired"]["covertrace_vs_prunerag"] = paired_compare(
            all_judgments["prunerag"], all_judgments["covertrace"]
        )
    if "covertrace" in all_judgments and "native" in all_judgments:
        summary["paired"]["covertrace_vs_native"] = paired_compare(
            all_judgments["native"], all_judgments["covertrace"]
        )
    if "prunerag" in all_judgments and "native" in all_judgments:
        summary["paired"]["prunerag_vs_native"] = paired_compare(
            all_judgments["native"], all_judgments["prunerag"]
        )

    out_path = suite_dir / f"summary_{args.suite}_minilm.json"
    write_json(out_path, summary)
    print(f"\nSaved summary -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
