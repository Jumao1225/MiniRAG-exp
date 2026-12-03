"""Fairness evaluation: Judge all 637 Original MiniRAG answers using the EXACT same
JUDGE_SYSTEM rubric and model as eval_full637_metrics.py (full637_prune_mini_v21),
then compute exact paired McNemar p-values across all 637 queries (overall + Single/Multi/Null).
"""

import argparse
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluate_results import score
from eval_v2_metrics import JUDGE_SYSTEM, RUNS_ROOT, summarize_deterministic
from run_prototype import call_chat, extract_json_block, load_api_config, read_json, write_json

QUERY_SET_PATH = ROOT / "dataset/LiHua-World/qa/query_set.json"
ORIG_RUN = ROOT / "experiments/full_lihua_acc_20261021/runs/original637_20261026"


def exact_mcnemar_p(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def load_original_637():
    by_qid = {}
    by_ctx_sha_q = {}
    for f in (ORIG_RUN / "responses").glob("*.json"):
        d = read_json(f)
        if d.get("method") != "Original" or not d.get("answer"):
            continue
        qid = str(d["query_id"])
        by_qid[qid] = d["answer"]
        cpath = ORIG_RUN / "contexts" / f"{qid}.json"
        if cpath.exists():
            cd = read_json(cpath)
            key = (cd["question"], cd["methods"]["Original"].get("context_sha256"))
            by_ctx_sha_q[key] = d["answer"]

    records = {}
    for i in range(637):
        qid = str(i)
        cd = read_json(ORIG_RUN / "contexts" / f"{qid}.json")
        om = cd["methods"]["Original"]
        ans = by_qid.get(qid)
        if ans is None:
            ans = by_ctx_sha_q.get((cd["question"], om.get("context_sha256")), "")
        if not ans:
            raise ValueError(f"Could not resolve Original answer for qid={qid}")
        records[qid] = {
            "query_id": qid,
            "question": cd["question"],
            "type": cd.get("type", "Unknown"),
            "context": om.get("context") or "",
            "answer": ans,
        }
    return records


def judge_original_one(base_url, model, api_key, rec: dict, ref: str, qtype: str, max_retries: int = 5) -> dict:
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
        f"Retrieved Context/Evidence:\n{rec['context'][:12000]}\n\n"
        f"Model Answer to Evaluate:\n{rec['answer']}"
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
            print(f"  [RETRY] Orig Q{rec['query_id']} attempt={attempt} err={type(exc).__name__}: {exc}; sleep {delay}s", flush=True)
            time.sleep(delay)
    return {
        "task_verdict": "error",
        "support_verdict": "error",
        "rationale": f"Failed after {max_retries} retries: {last_err}",
    }


def is_pos(jres: dict, qtype: str, metric: str) -> bool:
    tv = jres.get("task_verdict")
    sv = jres.get("support_verdict")
    if metric == "task_correct":
        return tv == "correct" or (qtype == "Null" and tv == "abstain")
    if metric == "fully_supported":
        return sv == "fully_supported"
    if metric == "fully_supported_incl_faithful":
        return sv == "fully_supported" or (qtype == "Null" and sv == "faithful_abstention")
    if metric == "correct_and_supported":
        return tv == "correct" and sv == "fully_supported"
    if metric == "correct_and_supported_incl_faithful":
        return (tv == "correct" and sv == "fully_supported") or (
            qtype == "Null" and tv in ("correct", "abstain") and sv in ("fully_supported", "faithful_abstention")
        )
    raise ValueError(metric)


def paired_compare(qids, qset, orig_j, prune_j):
    metrics = [
        "task_correct",
        "fully_supported",
        "fully_supported_incl_faithful",
        "correct_and_supported",
        "correct_and_supported_incl_faithful",
    ]
    out = {"n": len(qids)}
    for m in metrics:
        oc = pc = imp = deg = 0
        for q in qids:
            qt = qset[q]["type"]
            o = is_pos(orig_j[q], qt, m)
            p = is_pos(prune_j[q], qt, m)
            oc += o; pc += p
            if not o and p: imp += 1
            elif o and not p: deg += 1
        n = len(qids)
        out[m] = {
            "original": f"{oc}/{n} ({oc/n*100:.2f}%)",
            "prune_v21": f"{pc}/{n} ({pc/n*100:.2f}%)",
            "diff_pp": round((pc - oc) / n * 100, 2),
            "improved": imp,
            "degraded": deg,
            "exact_mcnemar_p": round(exact_mcnemar_p(imp, deg), 6),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prune-run", default="full637_prune_mini_v21")
    ap.add_argument("--interval", type=float, default=1.5)
    args = ap.parse_args()

    qset = read_json(QUERY_SET_PATH)
    orig_recs = load_original_637()
    qids = sorted(qset.keys(), key=int)

    prune_dir = RUNS_ROOT / args.prune_run
    orig_judge_dir = prune_dir / "original_fairness_judge"
    orig_judge_dir.mkdir(parents=True, exist_ok=True)
    prune_judge_dir = prune_dir / "judge_eval"

    base_url, model, api_key = load_api_config()
    done_before = sum(1 for q in qids if (orig_judge_dir / f"Q{q}.json").exists())
    print(f"Starting identical-rubric Original 637 judge: total={len(qids)}, already_done={done_before}", flush=True)

    orig_j = {}
    prune_j = {}
    for idx, q in enumerate(qids, 1):
        rec = orig_recs[q]
        qtype = qset[q].get("type", "Unknown")
        ref = qset[q].get("answer", "")
        jf = orig_judge_dir / f"Q{q}.json"
        if jf.exists():
            jres = read_json(jf)
            if jres.get("task_verdict") == "error":
                jres = None
        else:
            jres = None

        if jres is None:
            jres = judge_original_one(base_url, model, api_key, rec, ref, qtype)
            jres["query_id"] = q
            jres["type"] = qtype
            write_json(jf, jres)
            print(f"[{idx:3d}/637] Orig Q{q} ({qtype}): {jres.get('task_verdict')} / {jres.get('support_verdict')}", flush=True)
            if args.interval > 0:
                time.sleep(args.interval)

        orig_j[q] = jres
        prune_j[q] = read_json(prune_judge_dir / f"Q{q}.json")

    by_type = defaultdict(list)
    for q in qids:
        by_type[qset[q]["type"]].append(q)

    report = {
        "judge_model": model,
        "rubric": "identical JUDGE_SYSTEM (eval_v2_metrics.py)",
        "overall_637": paired_compare(qids, qset, orig_j, prune_j),
        "by_type": {
            t: paired_compare(by_type[t], qset, orig_j, prune_j)
            for t in ("Single", "Multi", "Null")
        },
        "original_task_counts": dict(Counter(orig_j[q].get("task_verdict") for q in qids)),
        "original_support_counts": dict(Counter(orig_j[q].get("support_verdict") for q in qids)),
    }
    out_path = prune_dir / "fairness_comparison_637.json"
    write_json(out_path, report)
    print("\n=== IDENTICAL-RUBRIC FAIRNESS COMPARISON (ALL 637) ===", flush=True)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
