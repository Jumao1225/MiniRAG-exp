"""Score and seal a two-arm native retrieval run before Agnes evaluation."""
import argparse
import asyncio
from collections import Counter
import json
from pathlib import Path
from statistics import median
from unittest.mock import patch

import paired
from minirag.utils import csv_string_to_list, encode_string_by_tiktoken
from resume_answers import ResumeModel
from trace_followup import BASE, INDEX, RUN, evidence_chunks

ARMS = ("original", "intervention")


def sources(context):
    return context.split("-----Sources-----\n```csv\n", 1)[1].rsplit("\n```", 1)[0] if context else ""


def score(run, queries):
    gold = evidence_chunks()
    chunks = paired.read(INDEX / "kv_store_text_chunks.json")
    diagnosis = paired.read(RUN / "diagnosis.json")["per_query"]
    diagnosed_recoveries = Counter()
    eligible_cases = {}
    totals = Counter()
    per_query = {}
    checksums = {}
    token_counts = {arm: [] for arm in ARMS}
    token_cache = {}
    for query in queries:
        qid = query["qid"]
        file = run / "retrieval" / f"{qid}.json"
        rows = paired.read(file)
        checksums[qid] = paired.sha(file)
        verdicts = {}
        for arm in ARMS:
            row = rows[arm]
            if "error" in row:
                totals[f"{arm}_retrieval_failures"] += 1
                continue
            final_chunks = set(row["stages"]["sources"])
            facts = {i for i, ids in enumerate(gold[qid]) if final_chunks & ids}
            source_text = sources(row["context"])
            actual = Counter(paired.normalized_space(part[1])
                             for part in csv_string_to_list(source_text)[1:])
            expected = Counter(paired.normalized_space(chunks[cid]["content"]) for cid in final_chunks)
            if actual != expected:
                raise ValueError(f"Final Sources mismatch: {qid}/{arm}")
            if source_text not in token_cache:
                token_cache[source_text] = len(encode_string_by_tiktoken(source_text))
            tokens = token_cache[source_text]
            token_counts[arm].append(tokens)
            complete = bool(gold[qid]) and len(facts) == len(gold[qid])
            verdicts[arm] = dict(facts=sorted(facts), complete=complete, tokens=tokens)
            totals.update({f"{arm}_complete": complete, f"{arm}_facts": len(facts),
                           f"{arm}_tokens": tokens, f"{arm}_no_context": row["context"] is None})
        events = rows["intervention"].get("replacements", [])
        final_ids = set(rows["intervention"].get("stages", {}).get("sources", []))
        original_ids = set(rows["original"].get("stages", {}).get("sources", []))
        incoming_ids = {event["incoming"] for event in events}
        relevant_ids = set().union(*gold[qid])
        totals.update(replaced_questions=bool(events), replacements=len(events),
                      incoming_in_final=sum(event["incoming"] in final_ids for event in events),
                      incoming_new_to_final=sum(
                          event["incoming"] in final_ids - original_ids for event in events
                      ),
                      evidence_incoming_in_final=sum(
                          event["incoming"] in final_ids & relevant_ids for event in events
                      ))
        if len(verdicts) == len(ARMS):
            before, after = (verdicts[arm] for arm in ARMS)
            gained = sorted(set(after["facts"]) - set(before["facts"]))
            lost = sorted(set(before["facts"]) - set(after["facts"]))
            direct_gains = [i for i in gained if incoming_ids & final_ids & gold[qid][i]]
            for missed in diagnosis.get(str(qid), []):
                fact = missed["fact"]
                if fact in gained:
                    diagnosed_recoveries[missed["stage"]] += 1
                if any(swap["within_budget"] for swap in missed["swaps"]):
                    evidence_incoming = sorted(gold[qid][fact] & incoming_ids)
                    eligible_cases.setdefault(qid, []).append({
                        "fact": fact, "selected_as_incoming": evidence_incoming,
                        "incoming_in_final": sorted(set(evidence_incoming) & final_ids),
                        "fact_recovered": fact in gained,
                    })
            changed = rows["original"]["context"] != rows["intervention"]["context"]
            if changed and not events:
                raise ValueError(f"Context changed without a replacement: {qid}")
            totals.update(pairs=1, facts_gained=len(gained), facts_lost=len(lost),
                          questions_gained=bool(gained), questions_lost=bool(lost),
                          complete_gained=after["complete"] and not before["complete"],
                          complete_lost=before["complete"] and not after["complete"],
                          context_changed=changed, facts_gained_in_incoming_block=len(direct_gains))
            verdicts.update(gained=gained, lost=lost, gained_in_incoming_block=direct_gains)
        per_query[qid] = verdicts
    paired.write(run / "retrieval_metrics.json", {
        "questions": len(queries), "with_gold": sum(bool(facts) for facts in gold.values()),
        "gold_facts": sum(map(len, gold.values())), "totals": totals, "per_query": per_query,
        "diagnosed_recoveries": diagnosed_recoveries, "diagnostic_budget_eligible_cases": eligible_cases,
        "tokens": {arm: dict(mean=sum(values) / len(values), median=median(values))
                   for arm, values in token_counts.items() if values},
    })
    paired.freeze(run / "retrieval_seal.json", checksums)
    print(dict(totals), flush=True)


class SharedCacheModel(ResumeModel):
    def __init__(self):
        super().__init__()
        self.request_locks = {}

    async def __call__(self, *args, **kwargs):
        key = paired.digest([args, kwargs])
        async with self.request_locks.setdefault(key, asyncio.Lock()):
            return await super().__call__(*args, **kwargs)


async def evaluate_query(query, model, reference, run, slots, timeout):
    qid = query["qid"]
    target = run / "answers" / f"{qid}.json"
    rows = paired.read(run / "retrieval" / f"{qid}.json")
    output = paired.read(target) if target.exists() else {}
    async with slots:
        for arm in ARMS:
            previous = output.get(arm, {})
            if "correct" in previous:
                continue
            row = rows[arm]
            if "error" in row:
                output[arm] = {"failure": "retrieval", "error": row["error"]}
                continue
            context = row["context"]
            try:
                answer = previous.get("answer")
                if answer is None:
                    async with asyncio.timeout(timeout):
                        answer = await model(
                            query["question"], system_prompt=paired.PROMPTS["rag_response"].format(
                                context_data=context, response_type=paired.QueryParam().response_type
                            ),
                        ) if context is not None else paired.PROMPTS["fail_response"]
                output[arm] = {"answer": answer, "native_fallback": context is None}
                paired.write(target, output)
                source_text = context.split("-----Sources-----", 1)[1] if context else ""
                async with asyncio.timeout(timeout):
                    judgment = paired.loads(await model(json.dumps({
                        "question": query["question"], "reference": reference,
                        "candidate": answer, "sources": source_text,
                    }, ensure_ascii=False), system_prompt=paired.JUDGE, temperature=0, max_tokens=256))
                if not isinstance(judgment, dict) or any(
                    type(judgment.get(key)) is not bool for key in ("correct", "supported")
                ):
                    raise ValueError("Invalid judgment")
                output[arm].update(correct=judgment["correct"], supported=bool(source_text) and judgment["supported"])
            except Exception as error:
                failed = output.setdefault(arm, {})
                failure = "judge" if "answer" in failed else "generation"
                failed.update(failure=failure, error=type(error).__name__)
                print(f"{qid}/{arm} {failure} failure: {type(error).__name__}", flush=True)
            paired.write(target, output)
    paired.write(target, output)
    print(f"answers {qid}", flush=True)


def answer_summary(run, queries):
    counters = {arm: Counter() for arm in ARMS}
    failures = {arm: [] for arm in ARMS}
    for query in queries:
        qid = query["qid"]
        output = paired.read(run / "answers" / f"{qid}.json")
        baseline = output["original"]
        for arm, result in output.items():
            count = counters[arm]
            if "failure" in result:
                count[result["failure"] + "_failures"] += 1
                failures[arm].append(qid)
            count["native_fallbacks"] += result.get("native_fallback", False)
            count["correct"] += result.get("correct", False)
            count["correct_supported"] += result.get("correct", False) and result.get("supported", False)
            if "correct" in baseline and "correct" in result:
                count["evaluated_pairs"] += 1
                for name, before, after in (
                    ("correct", baseline["correct"], result["correct"]),
                    ("supported", baseline["correct"] and baseline["supported"],
                     result["correct"] and result["supported"]),
                ):
                    count[f"{name}_improved"] += not before and after
                    count[f"{name}_degraded"] += before and not after
    return {"questions_per_arm": len(queries), "summary": counters, "failed_queries": failures}


async def answer(run, queries, *, workers=4, timeout=360):
    sealed = paired.read(run / "retrieval_seal.json")
    assert len(sealed) == len(queries) == 405
    model = SharedCacheModel()
    assert model.settings == paired.read(BASE / "protocol.json")["model"]
    reused = Counter()
    pending = []
    for query in queries:
        qid = query["qid"]
        file = run / "retrieval" / f"{qid}.json"
        assert paired.sha(file) == sealed[qid]
        rows = paired.read(file)
        prior = paired.read(BASE / "retrieval" / f"{qid}.json")
        prior_answers = paired.read(BASE / "answers" / f"{qid}.json")
        target = run / "answers" / f"{qid}.json"
        output = paired.read(target) if target.exists() else {}
        for arm in ARMS:
            if "error" in rows[arm] or "correct" in output.get(arm, {}):
                continue
            for label in ("accumulate", "original", "relations", "bonus", "all"):
                verdict = prior_answers.get(label, {})
                if ("correct" in verdict and "failure" not in verdict and "error" not in prior[label]
                        and rows[arm]["context"] == prior[label]["context"]):
                    output[arm] = {**verdict, "reused_arm": label}
                    break
        for arm, verdict in output.items():
            reused[arm] += "reused_arm" in verdict
        if output:
            paired.write(target, output)
        if any("correct" not in output.get(arm, {}) for arm in ARMS):
            pending.append(query)
    print(f"Exact-context verdicts reused {dict(reused)}; pending questions {len(pending)}", flush=True)
    gold = {q["qid"]: q["answer"] for q in paired.verify_dev("dev_evaluation.json")}
    slots = asyncio.Semaphore(workers)
    try:
        with patch.object(paired, "RUN", BASE):
            await asyncio.gather(*(evaluate_query(q, model, gold[q["qid"]], run, slots, timeout) for q in pending))
    finally:
        await model.client.close()
    summary = answer_summary(run, queries)
    summary["reused_verified_answers"] = reused
    summary["model_requests_and_cache_hits"] = {"requests": model.requests, "hits": model.hits}
    paired.write(run / "answer_summary.json", summary)
    print(summary, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("score", "answer"))
    parser.add_argument("run", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--request-timeout", type=int, default=360)
    args = parser.parse_args()
    queries = paired.verify_dev("dev_queries.json")
    protocol = paired.read(BASE / "protocol.json")
    assert paired.seal_index(INDEX) == protocol["index"]
    experiment = paired.read(args.run / "protocol.json")
    if (experiment["index"] != protocol["index"] or experiment["queries"] != protocol["questions"]
            or experiment["baseline_retrieval_seal"] != paired.sha(BASE / "retrieval_seal.json")):
        raise ValueError("Experiment inputs differ from the frozen baseline")
    for name, checksum in experiment["code"].items():
        if paired.sha(paired.ROOT / name) != checksum:
            raise ValueError(f"Experiment code changed: {name}")
    baseline_code = {Path(name).as_posix(): checksum for name, checksum in protocol["code"].items()}
    for name in ("experiments/native_mini_multihop/paired.py", "minirag/prompt.py", "reproduce/model_config.py"):
        if paired.sha(paired.ROOT / name) != baseline_code[name]:
            raise ValueError(f"Baseline answer configuration changed: {name}")
    if paired.JUDGE != protocol["judge"]:
        raise ValueError("Baseline judgment prompt changed")
    if args.stage == "score":
        score(args.run, queries)
    else:
        if args.workers < 1 or args.request_timeout < 1:
            parser.error("workers and request timeout must be positive")
        asyncio.run(answer(args.run, queries, workers=args.workers, timeout=args.request_timeout))
