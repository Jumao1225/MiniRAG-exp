"""Resilient 1/0/-1 ACC semantic evaluation for MultiHop-RAG 405 Qwen3B arms using evaluate_semantic.RUBRIC + agnes-3.0-flash.

Reads directly from <arm>/Q{qid}.json, saves resumable <arm>_mh405.semantic.jsonl checkpoints,
and outputs overall + per-question-type (inference / comparison / temporal / null) ACC breakdown.
"""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
MULTIHOP_DIR = ROOT / "experiments/native_mini_multihop"
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(MULTIHOP_DIR))
sys.path.insert(0, str(PROTO_DIR))

from evaluate_semantic import RUBRIC, identity, parse_judgment
import paired
from run_prototype import call_chat, load_api_config, read_json, write_json
from run_unified_prune_mini import ensure_reachable_opener


def eval_arm(arm: str, base_url: str, model: str, api_key: str, interval: float):
    adir = EXP_DIR / arm
    raw_q = paired.verify_dev("dev_queries.json")
    gold_map = {str(q["qid"]): q for q in paired.verify_dev("dev_evaluation.json")}
    qids = [str(q["qid"]) for q in raw_q if (adir / f"Q{q['qid']}.json").exists()]

    csv_path = EXP_DIR / f"{arm}_mh405.csv"
    rows = []
    qtypes = []
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Question", "Gold Answer", "minirag"])
        for qid in qids:
            rec = read_json(adir / f"Q{qid}.json")
            ans = (rec.get("answer") or "").replace("\n", " ").replace("\r", " ").strip()
            row = {
                "Question": rec["question"],
                "Gold Answer": gold_map[qid]["answer"],
                "minirag": ans,
            }
            w.writerow([row["Question"], row["Gold Answer"], row["minirag"]])
            rows.append(row)
            qtypes.append(gold_map[qid].get("question_type", "unknown"))

    target = EXP_DIR / f"{arm}_mh405.semantic.jsonl"
    completed = {}
    if target.exists():
        for line in target.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("judge_model") == model and item.get("score") in (-1, 0, 1):
                completed[item["id"]] = item

    print(f"[MH405 ACC 1/0/-1] arm={arm} model={model} total={len(rows)} resumed={len(completed)}", flush=True)
    results = []
    with target.open("a", encoding="utf-8") as out:
        for idx, (qid, row) in enumerate(zip(qids, rows), 1):
            key = identity(row)
            item = completed.get(key)
            if item is None:
                prompt = json.dumps(
                    {
                        "question": row["Question"],
                        "gold_answer": row["Gold Answer"],
                        "candidate_answer": row["minirag"],
                    },
                    ensure_ascii=False,
                )
                score = reason = None
                last_err = None
                for attempt in range(1, 7):
                    try:
                        resp = call_chat(
                            base_url, model, api_key, RUBRIC, prompt, max_tokens=512, json_mode=True
                        )
                        score, reason = parse_judgment(resp["content"])
                        break
                    except Exception as exc:
                        last_err = exc
                        delay = min(60, 8 * attempt)
                        print(f"  [ACC RETRY] Q{qid} attempt={attempt} err={type(exc).__name__}: {exc}; sleep {delay}s", flush=True)
                        time.sleep(delay)
                if score is None:
                    raise RuntimeError(f"Q{qid} failed after retries: {last_err}")
                item = {
                    "id": key,
                    "query_id": qid,
                    "judge_model": model,
                    "score": score,
                    "reason": reason,
                }
                out.write(json.dumps(item, ensure_ascii=False) + "\n")
                out.flush()
                completed[key] = item
                if idx % 20 == 0 or idx == len(rows):
                    cur_acc = sum(1 for r in results + [item] if r["score"] == 1) / idx * 100
                    print(f"  [{arm} {idx}/{len(rows)}] score={score} | running_ACC={cur_acc:.2f}%", flush=True)
                if interval > 0:
                    time.sleep(interval)
            results.append(item)

    counts = Counter(r["score"] for r in results)
    by_type_scores = defaultdict(Counter)
    for r, qt in zip(results, qtypes):
        by_type_scores[qt][r["score"]] += 1

    n = len(results)
    summary = {
        "dataset": "MultiHop-RAG-405",
        "arm": arm,
        "rows": n,
        "judge_model": model,
        "rubric": "correct=1, irrelevant/unanswerable=0, incorrect=-1",
        "counts": {str(k): counts.get(k, 0) for k in (-1, 0, 1)},
        "correct_rate": counts.get(1, 0) / n if n else 0.0,
        "ACC_pct": f"{counts.get(1, 0)}/{n} ({counts.get(1, 0)/n*100:.2f}%)" if n else "0/0",
        "by_type": {
            t: {
                "n": sum(by_type_scores[t].values()),
                "counts": {str(k): by_type_scores[t].get(k, 0) for k in (-1, 0, 1)},
                "ACC": round(by_type_scores[t].get(1, 0) / sum(by_type_scores[t].values()), 6),
                "ACC_pct": f"{by_type_scores[t].get(1, 0)}/{sum(by_type_scores[t].values())} ({by_type_scores[t].get(1, 0)/sum(by_type_scores[t].values())*100:.2f}%)",
            }
            for t in ("inference_query", "comparison_query", "temporal_query", "null_query")
            if sum(by_type_scores[t].values()) > 0
        },
    }
    summary_path = EXP_DIR / f"{arm}_mh405.semantic.summary.json"
    write_json(summary_path, summary)
    print(f"\n=== MH405 ACC SUMMARY ({arm}) ===", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="covertrace")
    ap.add_argument("--judge-model", default="agnes-3.0-flash")
    ap.add_argument("--interval", type=float, default=1.0)
    args = ap.parse_args()

    ensure_reachable_opener()
    base_url, default_model, api_key = load_api_config()
    model = args.judge_model.strip() or default_model

    for arm in [a.strip() for a in args.arms.split(",") if a.strip()]:
        eval_arm(arm, base_url, model, api_key, args.interval)


if __name__ == "__main__":
    main()
