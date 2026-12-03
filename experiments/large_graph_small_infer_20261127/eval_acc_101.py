"""Resilient 1/0/-1 ACC semantic evaluation using exact reproduce/evaluate_semantic.py RUBRIC + Agnes-2.5-Flash.

Reuses existing .semantic.jsonl checkpoints, uses json_mode=True & max_tokens=2048 & 429 retry,
and outputs overall + Single/Multi/Null ACC breakdown.
"""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(PROTO_DIR))

from evaluate_semantic import RUBRIC, identity, parse_judgment
from run_prototype import call_chat, load_api_config, read_json, write_json
from run_unified_prune_mini import ensure_reachable_opener

QUERY_SET_PATH = ROOT / "dataset/LiHua-World/qa/query_set.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--interval", type=float, default=1.5)
    args = ap.parse_args()

    ensure_reachable_opener()
    base_url, model, api_key = load_api_config()

    source = Path(args.input)
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    qset = read_json(QUERY_SET_PATH)
    qids = sorted(qset.keys(), key=int)
    qtypes = [qset[q].get("type", "Unknown") for q in qids]

    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)

    completed = {}
    if target.exists():
        for line in target.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("judge_model") == model and item.get("score") in (-1, 0, 1):
                completed[item["id"]] = item

    print(f"ACC 1/0/-1 eval ({model}): total={len(rows)}, resumed={len(completed)}", flush=True)
    results = []
    with target.open("a", encoding="utf-8") as out:
        for idx, row in enumerate(rows, 1):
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
                            base_url,
                            model,
                            api_key,
                            RUBRIC,
                            prompt,
                            max_tokens=2048,
                            json_mode=True,
                        )
                        score, reason = parse_judgment(resp["content"])
                        break
                    except Exception as exc:
                        last_err = exc
                        delay = min(60, 8 * attempt)
                        print(f"  [RETRY] row {idx} attempt={attempt} err={exc}; sleep {delay}s", flush=True)
                        time.sleep(delay)
                if score is None:
                    raise RuntimeError(f"Row {idx} failed after retries: {last_err}")
                item = {
                    "id": key,
                    "question": row["Question"],
                    "score": score,
                    "reason": reason,
                    "judge_model": model,
                }
                out.write(json.dumps(item, ensure_ascii=False) + "\n")
                out.flush()
                completed[key] = item
                if args.interval > 0:
                    time.sleep(args.interval)
            results.append(item)
            if idx % 20 == 0 or idx == len(rows):
                acc_so_far = sum(r["score"] == 1 for r in results) / len(results) * 100
                print(f"[{idx}/{len(rows)}] score={item['score']} | running_ACC={acc_so_far:.2f}%", flush=True)

    count = len(results)
    counts = {str(s): sum(r["score"] == s for r in results) for s in (-1, 0, 1)}
    by_type = {}
    if len(qtypes) == count:
        grouped = defaultdict(list)
        for qt, r in zip(qtypes, results):
            grouped[qt].append(r["score"])
        for qt in ("Single", "Multi", "Null"):
            vals = grouped.get(qt, [])
            if vals:
                c1 = sum(v == 1 for v in vals)
                c0 = sum(v == 0 for v in vals)
                cm1 = sum(v == -1 for v in vals)
                by_type[qt] = {
                    "n": len(vals),
                    "counts": {"-1": cm1, "0": c0, "1": c1},
                    "ACC": round(c1 / len(vals), 6),
                    "ACC_pct": f"{c1}/{len(vals)} ({c1 / len(vals) * 100:.2f}%)",
                }

    summary = {
        "rows": count,
        "judge_model": model,
        "rubric": "correct=1, irrelevant/unanswerable=0, incorrect=-1",
        "counts": counts,
        "correct_rate": counts["1"] / count if count else None,
        "ACC_pct": f"{counts['1']}/{count} ({counts['1'] / count * 100:.2f}%)" if count else None,
        "by_type": by_type,
    }
    summary_path = target.with_suffix(".summary.json")
    write_json(summary_path, summary)
    print("\n=== ACC SUMMARY ===", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
