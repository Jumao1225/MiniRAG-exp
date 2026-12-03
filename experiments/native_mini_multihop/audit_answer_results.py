"""Independently audit full answer coverage and summarize paired outcomes."""
import json
from collections import Counter
from math import comb
from pathlib import Path

RUN = Path(__file__).resolve().parent
ARMS = ("original", "accumulate", "relations", "bonus", "all")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def paired_counts(rows, arm, metric):
    outcomes = Counter((metric(row["original"]), metric(row[arm])) for row in rows)
    gained = outcomes[False, True]
    lost = outcomes[True, False]
    discordant = gained + lost
    p_value = min(1, 2 * sum(comb(discordant, k) for k in range(min(gained, lost) + 1))
                  / 2 ** discordant)
    return {"improved": gained, "degraded": lost, "exact_mcnemar_p": p_value}


def main():
    ids = set(read(RUN / "retrieval_seal.json"))
    if len(ids) != 405:
        raise ValueError("Expected 405 sealed development queries")
    rows = [read(RUN / "answers" / f"{qid}.json") for qid in sorted(ids)]
    missing = Counter(arm for row in rows for arm in ARMS
                      if any(type(row.get(arm, {}).get(key)) is not bool
                             for key in ("correct", "supported")) or "failure" in row.get(arm, {}))
    if missing:
        raise SystemExit(f"Pending verdicts by arm: {dict(missing)}")

    metrics = {
        "correct": lambda verdict: verdict["correct"],
        "correct_supported": lambda verdict: verdict["correct"] and verdict["supported"],
    }
    report = {"questions_per_arm": len(ids), "arms": {}}
    for arm in ARMS:
        report["arms"][arm] = {}
        for name, metric in metrics.items():
            count = sum(metric(row[arm]) for row in rows)
            report["arms"][arm][name] = {
                "count": count, "rate": count / len(ids),
                **paired_counts(rows, arm, metric),
            }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
