"""Unified Agnes-2.5-Flash paired judge for MultiHop-RAG 405 Qwen2.5-3B Main-Table Suite.

Uses the exact paired.JUDGE rubric from experiments/native_mini_multihop/paired.py and
eval_multihop405_prune.py, with resilient multi-key retry via run_prototype.call_chat.
Computes overall + by-question-type metrics and exact paired McNemar p-values across
native, prunerag, and covertrace arms.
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
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(MULTIHOP_DIR))
sys.path.insert(0, str(PROTO_DIR))

from json_repair import loads as repair_loads
import paired
from run_prototype import call_chat, load_api_config, read_json, write_json
from run_unified_prune_mini import ensure_reachable_opener


def exact_mcnemar_p(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def build_sources_text(rec: dict) -> str:
    if "context" in rec and rec["context"]:
        return str(rec["context"])[:16000]
    ev_scope = {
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
    return json.dumps(ev_scope, ensure_ascii=False)[:16000]


def judge_one(base_url: str, model: str, api_key: str, rec: dict, reference: str, max_retries: int = 5) -> dict:
    src = build_sources_text(rec)
    user_payload = json.dumps(
        {
            "question": rec["question"],
            "reference": reference,
            "candidate": rec.get("answer", ""),
            "sources": src,
        },
        ensure_ascii=False,
    )
    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = call_chat(
                base_url, model, api_key, paired.JUDGE, user_payload, max_tokens=256, json_mode=True
            )
            j = repair_loads(resp["content"])
            if not isinstance(j, dict) or any(type(j.get(k)) is not bool for k in ("correct", "supported")):
                raise ValueError(f"Invalid judgment: {resp['content'][:200]}")
            return {
                "query_id": rec["query_id"],
                "question_type": rec.get("question_type", "unknown"),
                "correct": j["correct"],
                "supported": bool(src) and j["supported"],
            }
        except Exception as exc:
            last_err = exc
            delay = min(60, 8 * attempt)
            print(f"  [JUDGE RETRY] Q{rec['query_id']} attempt={attempt} err={type(exc).__name__}: {exc}; sleep {delay}s", flush=True)
            time.sleep(delay)
    return {"query_id": rec["query_id"], "error": f"Failed after {max_retries} retries: {last_err}"}


def summarize_arm(qids: list[str], judgments: dict, records: dict) -> dict:
    valid = [q for q in qids if "correct" in judgments.get(q, {})]
    n = len(valid)
    c_cnt = sum(1 for q in valid if judgments[q]["correct"])
    cs_cnt = sum(1 for q in valid if judgments[q]["correct"] and judgments[q]["supported"])
    s_cnt = sum(1 for q in valid if judgments[q]["supported"])
    return {
        "n": n,
        "correct": f"{c_cnt}/{n} ({c_cnt/n*100:.2f}%)" if n else "0/0",
        "supported": f"{s_cnt}/{n} ({s_cnt/n*100:.2f}%)" if n else "0/0",
        "correct_and_supported": f"{cs_cnt}/{n} ({cs_cnt/n*100:.2f}%)" if n else "0/0",
        "avg_RN": round(sum(records[q].get("retrieval_calls", 0) for q in valid) / n, 2) if n else 0.0,
        "avg_llm_calls": round(sum(records[q].get("llm_calls", 0) for q in valid) / n, 2) if n else 0.0,
        "avg_latency_ms": round(sum(records[q].get("total_latency_ms", 0) for q in valid) / n, 1) if n else 0.0,
    }


def paired_compare(qids: list[str], ref_j: dict, cand_j: dict) -> dict:
    n = rc_cnt = rs_cnt = cc_cnt = cs_cnt = c_imp = c_deg = s_imp = s_deg = 0
    for q in qids:
        rj, cj = ref_j.get(q, {}), cand_j.get(q, {})
        if "correct" not in rj or "correct" not in cj:
            continue
        n += 1
        rc, rs = bool(rj["correct"]), bool(rj["correct"]) and bool(rj["supported"])
        cc, cs = bool(cj["correct"]), bool(cj["correct"]) and bool(cj["supported"])
        rc_cnt += rc; rs_cnt += rs; cc_cnt += cc; cs_cnt += cs
        if not rc and cc: c_imp += 1
        elif rc and not cc: c_deg += 1
        if not rs and cs: s_imp += 1
        elif rs and not cs: s_deg += 1
    return {
        "paired_n": n,
        "ref_correct": f"{rc_cnt}/{n} ({rc_cnt/n*100:.2f}%)" if n else "0/0",
        "cand_correct": f"{cc_cnt}/{n} ({cc_cnt/n*100:.2f}%)" if n else "0/0",
        "correct_diff_pp": round((cc_cnt - rc_cnt) / n * 100, 2) if n else 0.0,
        "correct_mcnemar_p": round(exact_mcnemar_p(c_imp, c_deg), 6),
        "ref_correct_and_supported": f"{rs_cnt}/{n} ({rs_cnt/n*100:.2f}%)" if n else "0/0",
        "cand_correct_and_supported": f"{cs_cnt}/{n} ({cs_cnt/n*100:.2f}%)" if n else "0/0",
        "supported_diff_pp": round((cs_cnt - rs_cnt) / n * 100, 2) if n else 0.0,
        "supported_mcnemar_p": round(exact_mcnemar_p(s_imp, s_deg), 6),
    }


def main():
    ap = argparse.ArgumentParser(description="MultiHop-RAG 405 Qwen3B Unified Judge")
    ap.add_argument("--arms", default="native,prunerag,covertrace")
    ap.add_argument("--judge-model", default="agnes-3.0-flash")
    ap.add_argument("--interval", type=float, default=1.0)
    args = ap.parse_args()

    ensure_reachable_opener()
    base_url, default_model, api_key = load_api_config()
    model = args.judge_model.strip() or default_model
    gold_map = {str(q["qid"]): q for q in paired.verify_dev("dev_evaluation.json")}
    all_qids = [str(q["qid"]) for q in paired.verify_dev("dev_queries.json")]

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    all_records, all_judgments = {}, {}

    for arm in arms:
        adir = EXP_DIR / arm
        if not adir.exists():
            continue
        jdir = EXP_DIR / f"judge_{arm}"
        jdir.mkdir(parents=True, exist_ok=True)
        qids = [q for q in all_qids if (adir / f"Q{q}.json").exists()]
        recs, juds = {}, {}
        for idx, q in enumerate(qids, 1):
            rec = read_json(adir / f"Q{q}.json")
            recs[q] = rec
            jf = jdir / f"Q{q}.json"
            jres = read_json(jf) if jf.exists() else None
            if jres is None or "correct" not in jres:
                jres = judge_one(base_url, model, api_key, rec, gold_map[q]["answer"])
                write_json(jf, jres)
                print(
                    f"[JUDGE {arm} {idx}/{len(qids)}] Q{q} ({gold_map[q].get('question_type')}): "
                    f"correct={jres.get('correct')} supported={jres.get('supported')}",
                    flush=True,
                )
                if args.interval > 0:
                    time.sleep(args.interval)
            juds[q] = jres
        all_records[arm] = recs
        all_judgments[arm] = juds

    by_type = defaultdict(list)
    for q in all_qids:
        by_type[gold_map[q].get("question_type", "unknown")].append(q)

    report = {"dataset": "MultiHop-RAG-405", "judge_model": model, "arms": {}, "paired": {}}
    for arm in arms:
        if arm not in all_judgments:
            continue
        qids = list(all_judgments[arm].keys())
        report["arms"][arm] = {
            "overall": summarize_arm(qids, all_judgments[arm], all_records[arm]),
            "by_type": {
                t: summarize_arm([q for q in by_type[t] if q in all_judgments[arm]], all_judgments[arm], all_records[arm])
                for t in ("inference_query", "comparison_query", "temporal_query", "null_query")
                if any(q in all_judgments[arm] for q in by_type[t])
            },
        }

    for ref, cand in (("native", "prunerag"), ("native", "covertrace"), ("prunerag", "covertrace")):
        if ref in all_judgments and cand in all_judgments:
            shared = [q for q in all_qids if q in all_judgments[ref] and q in all_judgments[cand]]
            report["paired"][f"{cand}_vs_{ref}"] = paired_compare(shared, all_judgments[ref], all_judgments[cand])

    out_path = EXP_DIR / "summary_multihop405_qwen3b.json"
    write_json(out_path, report)
    print("\n=== MULTIHOP-405 QWEN3B MAIN-TABLE REPORT ===", flush=True)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
