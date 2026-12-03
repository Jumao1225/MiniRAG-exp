"""Full 637-query rubric-aligned LLM judge evaluation for Prune-MiniRAG runs.
Reuses the exact JUDGE_SYSTEM rubric and evidence scope from eval_v2_metrics.py,
adds retry resilience, per-query checkpointing (judge_eval/Q{qid}.json), and
outputs both overall 637 and per-type (Single/Multi/Null) unified metrics.
"""

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluate_results import score
from eval_v2_metrics import JUDGE_SYSTEM, RUNS_ROOT, load_run_answers, summarize_deterministic
from run_prototype import call_chat, extract_json_block, load_api_config, read_json, write_json

QUERY_SET_PATH = ROOT / "dataset/LiHua-World/qa/query_set.json"


def build_ev_scope(rec: dict) -> dict:
    return {
        "root_leaf_cards": (rec.get("root_fast_path") or {}).get("root_leaf_result"),
        "branches": [
            {
                "branch_id": b.get("branch_id"),
                "leaf_result": b.get("leaf_result"),
                "fallback_result": b.get("fallback_result"),
            }
            for b in (rec.get("branches") or [])
        ],
    }


def judge_one(base_url, model, api_key, rec: dict, ref: str, qtype: str, max_retries: int = 5) -> dict:
    ev_scope = build_ev_scope(rec)
    null_note = (
        "\nNote: The reference answer indicates this question is unanswerable from the corpus (Null). "
        "If the model accurately declines to answer due to missing evidence, set task_verdict='correct' "
        "(or 'abstain') and support_verdict='faithful_abstention'."
        if qtype == "Null"
        else ""
    )
    prompt = (
        f"Question:\n{rec['question']}\n\n"
        f"Reference Answer (for task truth check):\n{ref}{null_note}\n\n"
        f"Retrieved Structured Evidence:\n{json.dumps(ev_scope, ensure_ascii=False)[:12000]}\n\n"
        f"Model Answer to Evaluate:\n{rec.get('answer', '')}"
    )
    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = call_chat(
                base_url, model, api_key, JUDGE_SYSTEM, prompt, max_tokens=2048, json_mode=True
            )
            jres = extract_json_block(resp["content"])
            if not isinstance(jres, dict) or "task_verdict" not in jres or "support_verdict" not in jres:
                raise ValueError(f"Missing verdict keys: {resp['content'][:200]}")
            return jres
        except Exception as exc:
            last_err = exc
            delay = min(60, 10 * attempt)
            print(f"  [RETRY] Q{rec['query_id']} attempt={attempt} err={type(exc).__name__}: {exc}; sleep {delay}s", flush=True)
            time.sleep(delay)
    return {
        "task_verdict": "error",
        "support_verdict": "error",
        "rationale": f"Failed after {max_retries} retries: {last_err}",
    }


def summarize_subset(rows: list[dict], records_map: dict[str, dict], name: str) -> dict:
    n = len(rows)
    if n == 0:
        return {"subset": name, "n": 0}
    det_items = []
    for r in rows:
        q = r["query_id"]
        rec = records_map[q]
        em, f1, rl = score(rec.get("answer", ""), r["reference_answer"])
        det_items.append({"EM": em, "F1": f1, "ROUGE_L": rl, "answer": rec.get("answer", "")})
    out = summarize_deterministic(name, det_items)
    out["early_pruned_rate"] = round(sum(1 for r in rows if records_map[r["query_id"]].get("early_pruned")) / n, 4)
    out["avg_RN"] = round(sum(records_map[r["query_id"]].get("retrieval_calls", 0) for r in rows) / n, 2)

    tc = sum(1 for r in rows if r["task_correct"])
    # For Null questions, faithful_abstention or abstain is also an accurate abstention
    tc_with_null_abstain = sum(
        1 for r in rows
        if r["task_correct"] or (r["type"] == "Null" and r["task_verdict"] == "abstain")
    )
    fs = sum(1 for r in rows if r["fully_supported"])
    fs_with_faithful = sum(
        1 for r in rows
        if r["fully_supported"] or (r["type"] == "Null" and r["support_verdict"] == "faithful_abstention")
    )
    cs = sum(1 for r in rows if r["correct_and_supported"])
    cs_with_faithful = sum(
        1 for r in rows
        if r["correct_and_supported"] or (
            r["type"] == "Null"
            and r["task_verdict"] in ("correct", "abstain")
            and r["support_verdict"] in ("fully_supported", "faithful_abstention")
        )
    )
    out.update({
        "task_correct": f"{tc}/{n} ({tc/n*100:.2f}%)",
        "task_correct_incl_null_abstain": f"{tc_with_null_abstain}/{n} ({tc_with_null_abstain/n*100:.2f}%)",
        "fully_supported": f"{fs}/{n} ({fs/n*100:.2f}%)",
        "fully_supported_incl_faithful": f"{fs_with_faithful}/{n} ({fs_with_faithful/n*100:.2f}%)",
        "correct_and_supported": f"{cs}/{n} ({cs/n*100:.2f}%)",
        "correct_and_supported_incl_faithful": f"{cs_with_faithful}/{n} ({cs_with_faithful/n*100:.2f}%)",
        "task_counts": dict(Counter(r["task_verdict"] for r in rows)),
        "support_counts": dict(Counter(r["support_verdict"] for r in rows)),
    })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-name", default="full637_prune_mini_v21")
    ap.add_argument("--interval", type=float, default=2.0)
    args = ap.parse_args()

    qset = read_json(QUERY_SET_PATH)
    records_map = load_run_answers(args.run_name)
    qids = sorted(qset.keys(), key=int)
    missing = [q for q in qids if q not in records_map]
    if missing:
        raise ValueError(f"Missing {len(missing)} records in {args.run_name}: {missing[:10]}")

    base_url, model, api_key = load_api_config()
    judge_dir = RUNS_ROOT / args.run_name / "judge_eval"
    judge_dir.mkdir(parents=True, exist_ok=True)

    judged_rows = []
    done_before = sum(1 for q in qids if (judge_dir / f"Q{q}.json").exists())
    print(f"Starting full637 judge for {args.run_name}: total={len(qids)}, already_done={done_before}", flush=True)

    for idx, q in enumerate(qids, 1):
        rec = records_map[q]
        qtype = qset[q].get("type", "Unknown")
        ref = qset[q].get("answer", rec.get("reference_answer", ""))
        jf = judge_dir / f"Q{q}.json"
        if jf.exists():
            jres = read_json(jf)
            if jres.get("task_verdict") == "error":
                jres = None
        else:
            jres = None

        if jres is None:
            jres = judge_one(base_url, model, api_key, rec, ref, qtype)
            jres["query_id"] = q
            jres["type"] = qtype
            write_json(jf, jres)
            print(f"[{idx:3d}/637] Q{q} ({qtype}): {jres.get('task_verdict')} / {jres.get('support_verdict')}", flush=True)
            if args.interval > 0:
                time.sleep(args.interval)

        tv = jres.get("task_verdict")
        sv = jres.get("support_verdict")
        judged_rows.append({
            "query_id": q,
            "type": qtype,
            "reference_answer": ref,
            "task_verdict": tv,
            "support_verdict": sv,
            "task_correct": tv == "correct",
            "fully_supported": sv == "fully_supported",
            "correct_and_supported": (tv == "correct" and sv == "fully_supported"),
        })

    by_type = defaultdict(list)
    for r in judged_rows:
        by_type[r["type"]].append(r)

    report = {
        "run_name": args.run_name,
        "judge_model": model,
        "overall": summarize_subset(judged_rows, records_map, f"Prune-MiniRAG ({args.run_name}) ALL-637"),
        "by_type": {
            t: summarize_subset(by_type[t], records_map, f"{t} ({len(by_type[t])})")
            for t in ("Single", "Multi", "Null")
            if by_type[t]
        },
    }
    out_path = RUNS_ROOT / args.run_name / "full637_unified_metrics.json"
    write_json(out_path, report)
    print("\n=== FULL 637 UNIFIED METRICS ===", flush=True)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
