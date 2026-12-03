"""Resumable paired QA + Agnes Judge evaluation for LiHua-World (Original vs Submodular)."""
import argparse
import asyncio
from collections import Counter
import json
import math
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
MULTIHOP = ROOT / "experiments/native_mini_multihop"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(MULTIHOP))

os.environ["LLM_PROFILE"] = "default"

from json_repair import loads
from minirag import QueryParam
from minirag.prompt import PROMPTS
import paired
from followup_evaluation import SharedCacheModel

ARMS = ("original", "submodular")


def exact_mcnemar_p(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


async def eval_one(qid, ctx_row, reference, model, ans_dir, slots, timeout):
    target = ans_dir / f"{qid}.json"
    output = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    async with slots:
        for arm in ARMS:
            prev = output.get(arm, {})
            if "correct" in prev:
                continue
            context = ctx_row[arm]
            try:
                answer = prev.get("answer")
                if answer is None:
                    async with asyncio.timeout(timeout):
                        if context is not None:
                            answer = await model(
                                ctx_row["question"],
                                system_prompt=PROMPTS["rag_response"].format(
                                    context_data=context,
                                    response_type=QueryParam().response_type,
                                ),
                            )
                        else:
                            answer = PROMPTS["fail_response"]
                output[arm] = {"answer": answer, "native_fallback": context is None}
                target.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")

                source_text = context.split("-----Sources-----", 1)[1] if context and "-----Sources-----" in context else ""
                async with asyncio.timeout(timeout):
                    raw_judge = await model(
                        json.dumps(
                            {
                                "question": ctx_row["question"],
                                "reference": reference,
                                "candidate": answer,
                                "sources": source_text,
                            },
                            ensure_ascii=False,
                        ),
                        system_prompt=paired.JUDGE,
                        temperature=0,
                        max_tokens=256,
                    )
                judgment = loads(raw_judge)
                if not isinstance(judgment, dict) or any(
                    type(judgment.get(k)) is not bool for k in ("correct", "supported")
                ):
                    raise ValueError(f"Invalid judgment: {raw_judge[:200]}")
                output[arm].update(
                    correct=judgment["correct"],
                    supported=bool(source_text) and judgment["supported"],
                )
            except Exception as exc:
                failed = output.setdefault(arm, {})
                stage = "judge" if "answer" in failed else "generation"
                failed.update(failure=stage, error=type(exc).__name__)
                print(f"{qid}/{arm} {stage} failure: {type(exc).__name__}", flush=True)
            target.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"done qid={qid} ({ctx_row['type']})", flush=True)


def summarize(qids, qset, ans_dir):
    stats = {arm: Counter() for arm in ARMS}
    c_imp = c_deg = s_imp = s_deg = pairs = 0
    by_type = {}
    for qid in qids:
        t = qset[qid]["type"]
        bt = by_type.setdefault(t, {"n": 0, "orig_c": 0, "sub_c": 0, "orig_s": 0, "sub_s": 0})
        f = ans_dir / f"{qid}.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        for arm in ARMS:
            r = d.get(arm, {})
            if "correct" in r:
                stats[arm]["evaluated"] += 1
                stats[arm]["correct"] += int(r["correct"])
                stats[arm]["supported"] += int(r["correct"] and r["supported"])
            elif "failure" in r:
                stats[arm]["failures"] += 1
        if "correct" in d.get("original", {}) and "correct" in d.get("submodular", {}):
            pairs += 1
            bt["n"] += 1
            oc, sc = bool(d["original"]["correct"]), bool(d["submodular"]["correct"])
            os_ = oc and bool(d["original"]["supported"])
            ss_ = sc and bool(d["submodular"]["supported"])
            bt["orig_c"] += oc; bt["sub_c"] += sc
            bt["orig_s"] += os_; bt["sub_s"] += ss_
            if not oc and sc: c_imp += 1
            elif oc and not sc: c_deg += 1
            if not os_ and ss_: s_imp += 1
            elif os_ and not ss_: s_deg += 1

    report = {
        "total_target": len(qids),
        "evaluated_pairs": pairs,
        "arms": {k: dict(v) for k, v in stats.items()},
        "paired_diff": {
            "correct_improved": c_imp,
            "correct_degraded": c_deg,
            "correct_mcnemar_p": exact_mcnemar_p(c_imp, c_deg),
            "supported_improved": s_imp,
            "supported_degraded": s_deg,
            "supported_mcnemar_p": exact_mcnemar_p(s_imp, s_deg),
        },
        "by_type": by_type,
    }
    return report


async def main(run_dir: Path, subset: str, workers: int, timeout: int):
    qset = json.loads((ROOT / "dataset/LiHua-World/qa/query_set.json").read_text(encoding="utf-8"))
    ctx_dir = run_dir / "contexts"
    ans_dir = run_dir / "answers"
    ans_dir.mkdir(parents=True, exist_ok=True)
    resp_dir = run_dir / "responses"
    resp_dir.mkdir(parents=True, exist_ok=True)

    # Order: Multi (66) -> Single (506) -> Null (65)
    type_order = {"Multi": 0, "Single": 1, "Null": 2}
    all_qids = sorted(qset.keys(), key=lambda k: (type_order.get(qset[k]["type"], 9), int(k)))
    if subset == "multi":
        qids = [q for q in all_qids if qset[q]["type"] == "Multi"]
    else:
        qids = all_qids

    pending = []
    for qid in qids:
        f = ans_dir / f"{qid}.json"
        if f.exists():
            d = json.loads(f.read_text(encoding="utf-8"))
            if all("correct" in d.get(arm, {}) for arm in ARMS):
                continue
        pending.append(qid)

    print(f"Subset={subset}, total={len(qids)}, pending={len(pending)}", flush=True)
    paired.RUN = run_dir
    model = SharedCacheModel()
    slots = asyncio.Semaphore(workers)
    try:
        tasks = []
        for qid in pending:
            ctx_row = json.loads((ctx_dir / f"{qid}.json").read_text(encoding="utf-8"))
            tasks.append(eval_one(qid, ctx_row, qset[qid]["answer"], model, ans_dir, slots, timeout))
        await asyncio.gather(*tasks)
    finally:
        await model.client.close()

    report = summarize(qids, qset, ans_dir)
    out = run_dir / f"qa_summary_{subset}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--subset", choices=("multi", "all"), default="multi")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=360)
    args = parser.parse_args()
    asyncio.run(main(args.run_dir, args.subset, args.workers, args.timeout))
