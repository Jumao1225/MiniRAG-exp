"""Analyze completed prune_mini run results against frozen Original & TinyBERT baselines."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN_PER_Q = ROOT / "experiments/tinybert_answer_validation/runs/v1/per_query_answers.json"


def extract_yn(ans: str) -> str:
    if not ans:
        return "EMPTY"
    s = re.sub(r"[\*\#\_\`]", "", ans).strip()
    s = re.sub(
        r"^(Final Aggregated Answer|Final Answer|Answer|Based on [^\n:]+:)\s*",
        "",
        s,
        flags=re.I,
    ).strip()
    m = re.match(r"^(yes|no)\b", s, flags=re.I)
    if m:
        return m.group(1).capitalize()
    first_line = s.splitlines()[0].strip() if s.splitlines() else ""
    m2 = re.search(r"\b(yes|no)[.,!:]", first_line, flags=re.I)
    if m2:
        return m2.group(1).capitalize()
    if re.search(
        r"\b(cannot verify|insufficient|not enough|cannot confirm|unable to confirm)\b",
        s,
        flags=re.I,
    ):
        return "ABSTAIN"
    return "OTHER"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-name", default="all66_prune_mini_v1")
    args = ap.parse_args()

    run_dir = Path(__file__).resolve().parent / "runs" / args.run_name
    files = sorted(run_dir.glob("Q*_prune_mini.json"), key=lambda p: int(p.stem.split("_")[0][1:]))
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in files]

    per_q = json.loads(FROZEN_PER_Q.read_text(encoding="utf-8-sig"))
    all_qids = sorted({r["query_id"] for r in per_q if r["method"] == "TinyBERT"}, key=int)
    done_qids = {r["query_id"] for r in recs}
    missing_qids = [q for q in all_qids if q not in done_qids]

    n = len(recs)
    early = sum(1 for r in recs if r.get("early_pruned"))
    rn_dist = Counter(r.get("retrieval_calls") for r in recs)
    avg_rn = sum(r.get("retrieval_calls", 0) for r in recs) / n
    avg_lat = sum(r.get("total_latency_ms", 0) for r in recs) / n
    fb_used = sum(
        1 for r in recs if any(b.get("entity_fallback_used") for b in r.get("branches", []))
    )

    yn_total = 0
    yn_match = 0
    yn_abstain = 0
    yn_mismatch = []
    tiny_non_correct = []

    for r in recs:
        qid = r["query_id"]
        ref = (r.get("reference_answer") or "").strip()
        tv = (r.get("frozen_tinybert_verdict") or {}).get("task_verdict")
        sv = (r.get("frozen_tinybert_verdict") or {}).get("support_verdict")
        pred_yn = extract_yn(r.get("answer", ""))

        if tv != "correct":
            tiny_non_correct.append(
                {
                    "qid": qid,
                    "tiny_verdict": f"{tv}/{sv}",
                    "ref": ref,
                    "prune_pred_yn": pred_yn,
                    "early_pruned": r.get("early_pruned"),
                    "RN": r.get("retrieval_calls"),
                    "conf": round(r.get("root_token_confidence") or 0, 3),
                    "answer_preview": (r.get("answer") or "").strip().replace("\n", " ")[:180],
                }
            )

        if ref in ("Yes", "No"):
            yn_total += 1
            if pred_yn == ref:
                yn_match += 1
            elif pred_yn == "ABSTAIN":
                yn_abstain += 1
            else:
                yn_mismatch.append(
                    {
                        "qid": qid,
                        "ref": ref,
                        "pred": pred_yn,
                        "tiny_verdict": tv,
                        "early_pruned": r.get("early_pruned"),
                        "RN": r.get("retrieval_calls"),
                        "conf": round(r.get("root_token_confidence") or 0, 3),
                    }
                )

    report = {
        "completed": f"{n}/66",
        "remaining_qids": missing_qids,
        "early_pruned_count": early,
        "early_pruned_rate": round(early / n, 4),
        "entity_fallback_triggered": fb_used,
        "avg_retrieval_calls": round(avg_rn, 2),
        "rn_distribution": dict(sorted(rn_dist.items())),
        "avg_latency_sec": round(avg_lat / 1000, 1),
        "yes_no_check": {
            "total": yn_total,
            "polarity_match": yn_match,
            "polarity_acc": round(yn_match / yn_total, 4) if yn_total else 0,
            "abstain": yn_abstain,
            "mismatch_count": len(yn_mismatch),
            "mismatches": yn_mismatch,
        },
        "previously_tinybert_non_correct": tiny_non_correct,
    }
    out_path = run_dir / "analysis_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
