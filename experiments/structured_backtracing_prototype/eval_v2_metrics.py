"""Unified evaluation script comparing Original, TinyBERT, Prune-MiniRAG v2, and v2.1
on all 66 LiHua-World questions using identical metrics:
- Deterministic: EM, F1, ROUGE-L, Avg Answer Words, Early Pruned Rate, Avg RN
- Rubric-aligned Judge (--judge): task_correct, fully_supported_answer, correct_and_supported, EFR
"""

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluate_results import score
from run_prototype import call_chat, extract_json_block, load_api_config, read_json, write_json

FROZEN_PER_Q = ROOT / "experiments/tinybert_answer_validation/runs/v1/per_query_answers.json"
FROZEN_CONTEXTS = ROOT / "experiments/tinybert_answer_validation/runs/v1/contexts.json"
RUNS_ROOT = Path(__file__).resolve().parent / "runs"

JUDGE_SYSTEM = """You are an independent QA evaluator following a strict rubric.
Given a question, reference answer, retrieved context/evidence, and a model answer, judge:
1. task_verdict: one of ["correct", "incorrect", "partial", "abstain", "uncertain"]
   - "correct": target event/person and central comparison/list/value are correct (Yes/No agreement alone is insufficient if reasoning targets the wrong event).
   - "partial": incomplete list or partially right reasoning.
   - "abstain": explicitly declines to answer due to insufficient evidence.
   - "uncertain": genuinely ambiguous.
   - "incorrect": wrong conclusion or wrong target event.
2. support_verdict: one of ["fully_supported", "partially_supported", "unsupported", "faithful_abstention", "uncertain"]
   - "fully_supported": ALL substantive factual assertions (dates, numbers, roles, plans vs completion) in the answer are supported by the retrieved evidence.
   - "partially_supported": core answer may be right, but includes unsupported extra claims or minor factual errors.
   - "faithful_abstention": abstains accurately when evidence is missing.

Output STRICT JSON:
{
  "task_verdict": "...",
  "support_verdict": "...",
  "rationale": "1-2 sentence justification"
}"""


def load_run_answers(run_name: str) -> dict[str, dict]:
    d = RUNS_ROOT / run_name
    out = {}
    for p in d.glob("Q*_prune_mini.json"):
        rec = read_json(p)
        out[str(rec["query_id"])] = rec
    return out


def compute_efr(rows: list[dict]) -> dict:
    """PruneRAG Evidence Forgetting Rate (EFR):
    Proportion of gold-complete cases where the final answer is NOT task_correct.
    Also reports global EFR (divided by total N) matching PruneRAG Eq. (6).
    """
    n = len(rows)
    gold_comp = [r for r in rows if r["gold_complete"]]
    forgot = [r for r in gold_comp if not r["task_correct"]]
    return {
        "gold_complete_n": len(gold_comp),
        "forgot_n": len(forgot),
        "efr_conditional": round(len(forgot) / len(gold_comp), 4) if gold_comp else None,
        "efr_global_eq6": round(len(forgot) / n, 4) if n else None,
    }


def summarize_deterministic(name: str, items: list[dict]) -> dict:
    n = len(items)
    em = sum(x["EM"] for x in items) / n
    f1 = sum(x["F1"] for x in items) / n
    rl = sum(x["ROUGE_L"] for x in items) / n
    words = sum(len((x["answer"] or "").split()) for x in items) / n
    return {
        "method": name,
        "n": n,
        "EM": round(em, 4),
        "F1": round(f1, 4),
        "ROUGE_L": round(rl, 4),
        "avg_words": round(words, 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-name", default="all66_prune_mini_v2_isolated")
    ap.add_argument("--judge", action="store_true", help="Run rubric-aligned LLM judge for task_correct, fully_supported, and EFR")
    ap.add_argument("--interval", type=float, default=4.0)
    args = ap.parse_args()

    frozen = read_json(FROZEN_PER_Q)
    by_method = {"Original": {}, "TinyBERT": {}}
    for r in frozen:
        by_method[r["method"]][str(r["query_id"])] = r
    qids = sorted(by_method["TinyBERT"].keys(), key=int)

    v2 = load_run_answers("all66_prune_mini_v2")
    v21 = load_run_answers(args.run_name)

    det_table = []
    for m_name, m_map in [("Original", by_method["Original"]), ("TinyBERT", by_method["TinyBERT"])]:
        rows = []
        for q in qids:
            r = m_map[q]
            em, f1, rl = score(r["answer"], r["reference_answer"])
            rows.append({"EM": em, "F1": f1, "ROUGE_L": rl, "answer": r["answer"]})
        s = summarize_deterministic(m_name, rows)
        # Add frozen rubric metrics & EFR
        rubric_rows = [
            {
                "gold_complete": bool(m_map[q]["Gold_complete"]),
                "task_correct": bool(m_map[q]["task_correct"]),
                "fully_supported": bool(m_map[q]["fully_supported_answer"]),
                "correct_and_supported": bool(m_map[q]["correct_and_supported"]),
            }
            for q in qids
        ]
        s.update(
            {
                "task_correct": f"{sum(r['task_correct'] for r in rubric_rows)}/66 ({sum(r['task_correct'] for r in rubric_rows)/66*100:.1f}%)",
                "fully_supported": f"{sum(r['fully_supported'] for r in rubric_rows)}/66 ({sum(r['fully_supported'] for r in rubric_rows)/66*100:.1f}%)",
                "correct_and_supported": f"{sum(r['correct_and_supported'] for r in rubric_rows)}/66 ({sum(r['correct_and_supported'] for r in rubric_rows)/66*100:.1f}%)",
                "EFR": compute_efr(rubric_rows),
            }
        )
        det_table.append(s)

    for m_name, m_map in [("Prune-MiniRAG v2", v2), (f"Prune-MiniRAG ({args.run_name})", v21)]:
        if len(m_map) < len(qids):
            continue
        rows = []
        for q in qids:
            ans = m_map[q].get("answer", "")
            ref = by_method["TinyBERT"][q]["reference_answer"]
            em, f1, rl = score(ans, ref)
            rows.append({"EM": em, "F1": f1, "ROUGE_L": rl, "answer": ans})
        s = summarize_deterministic(m_name, rows)
        s["early_pruned_rate"] = round(sum(1 for q in qids if m_map[q].get("early_pruned")) / len(qids), 4)
        s["avg_RN"] = round(sum(m_map[q].get("retrieval_calls", 0) for q in qids) / len(qids), 2)
        det_table.append(s)

    if args.judge:
        base_url, model, api_key = load_api_config()
        contexts = read_json(FROZEN_CONTEXTS)
        judge_dir = RUNS_ROOT / args.run_name / "judge_eval"
        judge_dir.mkdir(parents=True, exist_ok=True)
        judged_rows = []
        for q in qids:
            jf = judge_dir / f"Q{q}.json"
            if jf.exists():
                jres = read_json(jf)
            else:
                rec = v21[q]
                ref = by_method["TinyBERT"][q]["reference_answer"]
                # Provide root context + branch summaries as evidence scope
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
                prompt = (
                    f"Question:\n{rec['question']}\n\n"
                    f"Reference Answer (for task truth check):\n{ref}\n\n"
                    f"Retrieved Structured Evidence:\n{json.dumps(ev_scope, ensure_ascii=False)[:12000]}\n\n"
                    f"Model Answer to Evaluate:\n{rec.get('answer', '')}"
                )
                resp = call_chat(
                    base_url, model, api_key, JUDGE_SYSTEM, prompt, max_tokens=2048, json_mode=True
                )
                jres = extract_json_block(resp["content"])
                jres["query_id"] = q
                write_json(jf, jres)
                print(f"[JUDGE] Q{q}: {jres.get('task_verdict')} / {jres.get('support_verdict')}", flush=True)
                if args.interval > 0:
                    time.sleep(args.interval)

            tv = jres.get("task_verdict")
            sv = jres.get("support_verdict")
            judged_rows.append(
                {
                    "query_id": q,
                    "gold_complete": bool(by_method["TinyBERT"][q]["Gold_complete"]),
                    "task_verdict": tv,
                    "support_verdict": sv,
                    "task_correct": tv == "correct",
                    "fully_supported": sv == "fully_supported",
                    "correct_and_supported": (tv == "correct" and sv == "fully_supported"),
                }
            )

        tc = sum(r["task_correct"] for r in judged_rows)
        fs = sum(r["fully_supported"] for r in judged_rows)
        cs = sum(r["correct_and_supported"] for r in judged_rows)
        det_table[-1].update(
            {
                "task_correct": f"{tc}/66 ({tc/66*100:.1f}%)",
                "fully_supported": f"{fs}/66 ({fs/66*100:.1f}%)",
                "correct_and_supported": f"{cs}/66 ({cs/66*100:.1f}%)",
                "task_counts": dict(Counter(r["task_verdict"] for r in judged_rows)),
                "support_counts": dict(Counter(r["support_verdict"] for r in judged_rows)),
                "EFR": compute_efr(judged_rows),
            }
        )

    out_path = RUNS_ROOT / args.run_name / "unified_metrics.json"
    write_json(out_path, det_table)
    print(json.dumps(det_table, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
