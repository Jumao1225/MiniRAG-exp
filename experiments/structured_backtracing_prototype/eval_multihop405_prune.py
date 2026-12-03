"""Identical-rubric paired judging for MultiHop-RAG 405 Prune-MiniRAG v2.1
against Original, MiniRAG-Fixed (accumulate), and Submodular baselines."""

import argparse
import asyncio
from collections import Counter
import json
import math
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
MULTIHOP = ROOT / "experiments/native_mini_multihop"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(MULTIHOP))

os.environ["LLM_PROFILE"] = "default"

from json_repair import loads
import paired
from followup_evaluation import SharedCacheModel

RUNS_ROOT = Path(__file__).resolve().parent / "runs"


def exact_mcnemar_p(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def build_sources_text(rec: dict) -> str:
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


async def judge_one(qid: str, rec: dict, reference: str, model, jdir: Path, slots, timeout: int):
    jf = jdir / f"Q{qid}.json"
    if jf.exists():
        d = json.loads(jf.read_text(encoding="utf-8"))
        if "correct" in d and "supported" in d:
            return
    async with slots:
        try:
            src = build_sources_text(rec)
            async with asyncio.timeout(timeout):
                raw = await model(
                    json.dumps(
                        {
                            "question": rec["question"],
                            "reference": reference,
                            "candidate": rec.get("answer", ""),
                            "sources": src,
                        },
                        ensure_ascii=False,
                    ),
                    system_prompt=paired.JUDGE,
                    temperature=0,
                    max_tokens=256,
                )
            j = loads(raw)
            if not isinstance(j, dict) or any(type(j.get(k)) is not bool for k in ("correct", "supported")):
                raise ValueError(f"Invalid judgment: {raw[:200]}")
            out = {"query_id": qid, "correct": j["correct"], "supported": bool(src) and j["supported"]}
        except Exception as exc:
            out = {"query_id": qid, "error": type(exc).__name__, "detail": str(exc)[:300]}
            print(f"[JUDGE ERR] Q{qid}: {type(exc).__name__}", flush=True)
        jf.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[JUDGED] Q{qid}: {out.get('correct')} / {out.get('supported')}", flush=True)


def compare_against(qids, prune_j, ref_name, ref_loader):
    n_pairs = rc_cnt = rs_cnt = pc_cnt = ps_cnt = 0
    c_imp = c_deg = s_imp = s_deg = 0
    for qid in qids:
        pj = prune_j.get(qid, {})
        rj = ref_loader(qid)
        if "correct" not in pj or "correct" not in rj:
            continue
        n_pairs += 1
        rc, rs = bool(rj["correct"]), bool(rj["correct"]) and bool(rj["supported"])
        pc, ps = bool(pj["correct"]), bool(pj["correct"]) and bool(pj["supported"])
        rc_cnt += rc; rs_cnt += rs; pc_cnt += pc; ps_cnt += ps
        if not rc and pc: c_imp += 1
        elif rc and not pc: c_deg += 1
        if not rs and ps: s_imp += 1
        elif rs and not ps: s_deg += 1
    return {
        "ref": ref_name,
        "paired_n": n_pairs,
        "ref_correct": f"{rc_cnt}/{n_pairs} ({rc_cnt/n_pairs*100:.2f}%)" if n_pairs else "0/0",
        "prune_correct": f"{pc_cnt}/{n_pairs} ({pc_cnt/n_pairs*100:.2f}%)" if n_pairs else "0/0",
        "correct_diff": f"+{c_imp}/-{c_deg}",
        "correct_mcnemar_p": round(exact_mcnemar_p(c_imp, c_deg), 6),
        "ref_supported": f"{rs_cnt}/{n_pairs} ({rs_cnt/n_pairs*100:.2f}%)" if n_pairs else "0/0",
        "prune_supported": f"{ps_cnt}/{n_pairs} ({ps_cnt/n_pairs*100:.2f}%)" if n_pairs else "0/0",
        "supported_diff": f"+{s_imp}/-{s_deg}",
        "supported_mcnemar_p": round(exact_mcnemar_p(s_imp, s_deg), 6),
    }


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-name", default="multihop405_prune_mini_v21")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=360)
    args = ap.parse_args()

    run_dir = RUNS_ROOT / args.run_name
    jdir = run_dir / "judge_eval"
    jdir.mkdir(parents=True, exist_ok=True)
    (run_dir / "responses").mkdir(parents=True, exist_ok=True)

    queries = paired.verify_dev("dev_queries.json")
    gold_map = {str(q["qid"]): q["answer"] for q in paired.verify_dev("dev_evaluation.json")}
    qids = [str(q["qid"]) for q in queries]

    paired.RUN = run_dir
    model = SharedCacheModel()
    slots = asyncio.Semaphore(args.workers)
    try:
        tasks = []
        for qid in qids:
            qfile = run_dir / f"Q{qid}_prune_mini.json"
            if not qfile.exists():
                continue
            rec = json.loads(qfile.read_text(encoding="utf-8"))
            tasks.append(judge_one(qid, rec, gold_map[qid], model, jdir, slots, args.timeout))
        await asyncio.gather(*tasks)
    finally:
        await model.client.close()

    prune_j = {
        qid: json.loads((jdir / f"Q{qid}.json").read_text(encoding="utf-8"))
        for qid in qids
        if (jdir / f"Q{qid}.json").exists()
    }
    base_ans = MULTIHOP / "answers"
    sub_ans = MULTIHOP / "trace_followup/submodular_coverage/answers"

    report = {
        "run_name": args.run_name,
        "judged_count": sum(1 for v in prune_j.values() if "correct" in v),
        "vs_original": compare_against(qids, prune_j, "Original", lambda q: json.loads((base_ans / f"{q}.json").read_text(encoding="utf-8"))["original"]),
        "vs_accumulate": compare_against(qids, prune_j, "MiniRAG-Fixed (accumulate)", lambda q: json.loads((base_ans / f"{q}.json").read_text(encoding="utf-8"))["accumulate"]),
        "vs_submodular": compare_against(qids, prune_j, "Submodular", lambda q: json.loads((sub_ans / f"{q}.json").read_text(encoding="utf-8"))["intervention"]),
    }
    out_path = run_dir / "multihop405_judge_comparison.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
