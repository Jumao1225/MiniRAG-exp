"""Phase 1 Prototype: Compare PruneRAG-style plain summary backtracing vs.
Graph-Anchored Structured Evidence Backtracing on frozen TinyBERT contexts.

Strict isolation:
- Reads frozen contexts from experiments/tinybert_answer_validation/runs/v1/contexts.json
- Never modifies any frozen experiment artifacts or minirag core code
- Never sends reference answers or gold labels to the LLM
"""

import argparse
import json
import math
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
FROZEN_RUN = ROOT / "experiments/tinybert_answer_validation/runs/v1"
OUT_ROOT = Path(__file__).resolve().parent / "runs"

# Audit-identified high-value diagnostic set (6 sufficient-evidence reasoning failures + Q30/Q39)
DEFAULT_DIAGNOSTIC_QIDS = ["3", "8", "10", "21", "22", "49"]

SUMMARY_EXTRACT_SYSTEM = """You are an evidence extraction assistant for retrieval-augmented QA.
Given a question and the retrieved Entities and Sources, write a concise plain-text evidence summary containing ONLY the facts from the provided context that are relevant to answering the question.
Include the exact Source IDs (e.g., [S0], [S5]) and timestamps when present.
Do not invent facts or use outside knowledge."""

SUMMARY_ANSWER_SYSTEM = """You are a grounded question-answering assistant.
Answer the question using ONLY the provided evidence summary.
- Be concise and direct (1 short paragraph or 2-4 sentences).
- Every factual claim must be supported by the provided evidence summary.
- Do not add unsupported extra details or assumptions.
- If the evidence is insufficient to answer reliably, state clearly what is missing."""

STRUCTURED_EXTRACT_SYSTEM = """You are a structured evidence extractor for multi-hop GraphRAG backtracing.
Given a question and retrieved Entities + Sources, decompose what needs to be checked and extract ONLY directly relevant evidence cards as a valid JSON object.

Output STRICT JSON with this schema:
{
  "required_checks": ["short description of sub-event/entity/comparison needed"],
  "evidence_cards": [
    {
      "target_check": "which required_check this card addresses",
      "target_entity": "main person/object/entity",
      "event": "exact event described (do NOT merge similar but distinct events)",
      "timestamp": "exact timestamp from source (e.g. 2026-01-21 10:00) or null",
      "status": "completed_or_confirmed | planned_or_scheduled | inquired_or_reminded | unknown",
      "source_id": "integer source id from Sources table, e.g. 0",
      "witness": "very short direct factual quote or paraphrase strictly from that source"
    }
  ],
  "missing_evidence": ["any required fact not witnessed in the provided sources"]
}

Strict rules:
1. Distinguish planned/scheduled/reminded events from actually completed/confirmed events.
2. Distinguish similar events (e.g., different repairs, different meetings, different messages) by exact participants, topic, and timestamp.
3. Only cite facts explicitly present in Sources (or Entities if corroborated). Never fabricate timestamps, completion status, or source IDs.
4. Keep evidence_cards focused (typically 2 to 8 most relevant cards)."""

STRUCTURED_AGGREGATE_SYSTEM = """You are a grounded reasoning aggregator for Bottom-Up Evidence Backtracing.
You are given a question and a set of structured evidence cards extracted from retrieved sources.

Follow these strict rules:
1. First, verify whether the evidence cards match the EXACT target event, entity, relation, and status asked by the question.
2. For temporal or numeric comparisons (e.g., before/after, days/weeks apart), compute the exact date difference carefully from the card timestamps. For pure temporal-order questions ("before"/"after"), compare the verified timestamps directly without requiring a causal link between the two events.
3. Never treat a planned/scheduled/reminded event as proof of actual completion unless a card has status "completed_or_confirmed" (though a lower bound from a scheduled future date or completion witness can still prove a threshold like "> 3 weeks").
4. Write a concise, direct final answer (2-4 sentences max) supported ONLY by the evidence cards, citing [S<id>] for key facts.
5. Do NOT include extra tangential claims, unverified names, or speculation.
6. Only state that evidence is insufficient if a fact strictly required to answer the question is absent or genuinely ambiguous."""


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load_api_config():
    cfg = dotenv_values(ROOT / ".env", encoding="utf-8-sig")
    base_url = (cfg.get("MODEL_BASE_URL") or os.environ.get("MODEL_BASE_URL", "")).rstrip("/")
    model = cfg.get("MODEL_NAME") or os.environ.get("MODEL_NAME", "")
    api_key = cfg.get("MODEL_API_KEY") or os.environ.get("MODEL_API_KEY", "")
    if not (base_url and model and api_key):
        raise RuntimeError("Missing MODEL_BASE_URL, MODEL_NAME, or MODEL_API_KEY in .env")
    return base_url, model, api_key


def compute_token_confidence(choice: dict):
    """Compute PruneRAG Eq. (4) confidence if provider returns token logprobs."""
    lp = choice.get("logprobs")
    if not isinstance(lp, dict):
        return None
    content = lp.get("content")
    if not isinstance(content, list) or not content:
        return None
    vals = [tok.get("logprob") for tok in content if isinstance(tok, dict) and isinstance(tok.get("logprob"), (int, float))]
    if not vals:
        return None
    return float(math.exp(sum(vals) / len(vals)))


_API_ENDPOINT_POOL: list[tuple[str, str]] = []
_ACTIVE_KEY_IDX: int = 0


def load_api_endpoint_pool(primary_url: str = "", primary_key: str = "") -> list[tuple[str, str]]:
    global _API_ENDPOINT_POOL
    if not _API_ENDPOINT_POOL:
        cfg = dotenv_values(ROOT / ".env", encoding="utf-8-sig")
        p_url = (primary_url or cfg.get("MODEL_BASE_URL") or os.environ.get("MODEL_BASE_URL", "")).strip().rstrip("/")
        b_url = (cfg.get("MODEL_BASE_URL_BACKUP") or os.environ.get("MODEL_BASE_URL_BACKUP", "") or p_url).strip().rstrip("/")
        candidates = [
            (p_url, primary_key),
            (p_url, cfg.get("MODEL_API_KEY") or os.environ.get("MODEL_API_KEY", "")),
            (b_url, cfg.get("MODEL_API_KEY_BACKUP") or os.environ.get("MODEL_API_KEY_BACKUP", "")),
            (b_url, cfg.get("MODEL_API_KEY_BACKUP_2") or os.environ.get("MODEL_API_KEY_BACKUP_2", "")),
        ]
        pool = []
        for u, k in candidates:
            u, k = (u or "").strip().rstrip("/"), (k or "").strip()
            if u and k and (u, k) not in pool:
                pool.append((u, k))
        _API_ENDPOINT_POOL = pool
    elif primary_url and primary_key and (primary_url.rstrip("/"), primary_key) not in _API_ENDPOINT_POOL:
        _API_ENDPOINT_POOL.insert(0, (primary_url.rstrip("/"), primary_key))
    return _API_ENDPOINT_POOL


def call_chat(
    base_url: str,
    model: str,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    *,
    max_tokens: int = 1024,
    request_logprobs: bool = False,
    json_mode: bool = False,
    timeout: int = 180,
):
    global _ACTIVE_KEY_IDX
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if request_logprobs:
        payload["logprobs"] = True
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    body_bytes = json.dumps(payload).encode("utf-8")
    pool = load_api_endpoint_pool(base_url, api_key)
    attempt = 0
    tried_keys_in_round = 0
    while True:
        current_url, current_key = pool[_ACTIVE_KEY_IDX % len(pool)] if pool else (base_url.rstrip("/"), api_key)
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {current_key}",
        }
        req = urllib.request.Request(
            f"{current_url}/chat/completions",
            data=body_bytes,
            headers=headers,
            method="POST",
        )
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
            break
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")[:2000]
            for _, k in pool or [(current_url, current_key)]:
                body = body.replace(k, "[REDACTED]")
            if e.code == 401 and len(pool) > 1:
                bad_slot = _ACTIVE_KEY_IDX % len(pool)
                print(f"  [401 invalid token] disabling endpoint slot #{bad_slot + 1}/{len(pool)} and falling back ...", flush=True)
                pool.pop(bad_slot)
                _ACTIVE_KEY_IDX = 0
                tried_keys_in_round = 0
                time.sleep(2)
                continue
            if e.code == 429:
                tried_keys_in_round += 1
                if len(pool) > 1 and tried_keys_in_round < len(pool):
                    _ACTIVE_KEY_IDX = (_ACTIVE_KEY_IDX + 1) % len(pool)
                    print(f"  [429 rate limit] switching to endpoint slot #{_ACTIVE_KEY_IDX + 1}/{len(pool)} ({pool[_ACTIVE_KEY_IDX][0]}) and retrying in 2s ...", flush=True)
                    time.sleep(2)
                    continue
                if len(pool) > 1:
                    _ACTIVE_KEY_IDX = (_ACTIVE_KEY_IDX + 1) % len(pool)
                    tried_keys_in_round = 0
                wait_s = min(300, 20 * (2 ** min(attempt, 4)))
                attempt += 1
                print(f"  [429 rate limit] all {len(pool)} slot(s) limited; waiting {wait_s}s before retry #{attempt} (next slot #{_ACTIVE_KEY_IDX + 1}) ...", flush=True)
                time.sleep(wait_s)
                continue
            # Fallback if provider rejects logprobs or response_format
            if e.code == 400 and (request_logprobs or json_mode):
                return call_chat(
                    current_url,
                    model,
                    current_key,
                    system_prompt,
                    user_prompt,
                    max_tokens=max_tokens,
                    request_logprobs=False,
                    json_mode=False,
                    timeout=timeout,
                )
            raise RuntimeError(f"HTTP {e.code}: {body}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if "10061" in str(e):
                print("  [network error 10061] dead local proxy detected; switching to direct connection.", flush=True)
                urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
            wait_s = min(180, 15 * (2 ** min(attempt, 4)))
            attempt += 1
            print(f"  [network error: {e}] waiting {wait_s}s before retry #{attempt} ...", flush=True)
            time.sleep(wait_s)
            continue

    latency_ms = round((time.monotonic() - t0) * 1000, 1)
    obj = json.loads(raw)
    choice = obj["choices"][0]
    content = choice["message"]["content"]
    confidence = compute_token_confidence(choice)
    return {
        "content": content,
        "finish_reason": choice.get("finish_reason"),
        "usage": obj.get("usage"),
        "reported_model": obj.get("model"),
        "latency_ms": latency_ms,
        "has_logprobs": choice.get("logprobs") is not None,
        "token_confidence": confidence,
    }


def extract_json_block(text: str):
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    try:
        return json.loads(text)
    except Exception:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                pass
    return {"parse_error": True, "raw_text": text}


def run_summary_backtracing(base_url, model, api_key, question, context, *, request_logprobs=False, interval=2.0):
    user_extract = f"Question:\n{question}\n\nRetrieved Context:\n{context}"
    step1 = call_chat(
        base_url, model, api_key, SUMMARY_EXTRACT_SYSTEM, user_extract, max_tokens=4096, request_logprobs=False
    )
    if interval > 0:
        time.sleep(interval)
    user_answer = f"Question:\n{question}\n\nEvidence Summary:\n{step1['content']}"
    step2 = call_chat(
        base_url, model, api_key, SUMMARY_ANSWER_SYSTEM, user_answer, max_tokens=4096, request_logprobs=request_logprobs
    )
    return {
        "method": "summary_backtracing",
        "evidence_summary": step1["content"],
        "answer": step2["content"],
        "token_confidence": step2["token_confidence"],
        "has_logprobs": step2["has_logprobs"],
        "step1_usage": step1["usage"],
        "step2_usage": step2["usage"],
        "total_latency_ms": round(step1["latency_ms"] + step2["latency_ms"], 1),
    }


def run_structured_backtracing(base_url, model, api_key, question, context, *, request_logprobs=False, interval=2.0):
    user_extract = f"Question:\n{question}\n\nRetrieved Context:\n{context}"
    step1 = call_chat(
        base_url,
        model,
        api_key,
        STRUCTURED_EXTRACT_SYSTEM,
        user_extract,
        max_tokens=4096,
        request_logprobs=False,
        json_mode=True,
    )
    cards_obj = extract_json_block(step1["content"])
    if interval > 0:
        time.sleep(interval)
    user_agg = (
        f"Question:\n{question}\n\n"
        f"Structured Evidence Cards:\n{json.dumps(cards_obj, ensure_ascii=False, indent=2)}"
    )
    step2 = call_chat(
        base_url,
        model,
        api_key,
        STRUCTURED_AGGREGATE_SYSTEM,
        user_agg,
        max_tokens=4096,
        request_logprobs=request_logprobs,
    )
    return {
        "method": "structured_backtracing",
        "structured_cards": cards_obj,
        "answer": step2["content"],
        "token_confidence": step2["token_confidence"],
        "has_logprobs": step2["has_logprobs"],
        "step1_usage": step1["usage"],
        "step2_usage": step2["usage"],
        "total_latency_ms": round(step1["latency_ms"] + step2["latency_ms"], 1),
    }


def main():
    ap = argparse.ArgumentParser(description="Phase 1 Structured Backtracing Prototype")
    ap.add_argument("--run-name", default="smoke_v1", help="Subdirectory under runs/")
    ap.add_argument(
        "--qids",
        default=",".join(DEFAULT_DIAGNOSTIC_QIDS),
        help="Comma-separated query IDs or 'all' for all 66 frozen queries",
    )
    ap.add_argument(
        "--methods",
        default="summary_backtracing,structured_backtracing",
        help="Comma-separated methods to run",
    )
    ap.add_argument("--interval", type=float, default=2.0, help="Seconds between API calls")
    ap.add_argument("--probe-logprobs", action="store_true", help="Request token logprobs on answer step")
    args = ap.parse_args()

    base_url, model, api_key = load_api_config()
    contexts = read_json(FROZEN_RUN / "contexts.json")
    per_query = read_json(FROZEN_RUN / "per_query_answers.json")
    tiny_baseline = {r["query_id"]: r for r in per_query if r["method"] == "TinyBERT"}

    if args.qids.strip().lower() == "all":
        qids = sorted(contexts.keys(), key=int)
    else:
        qids = [x.strip() for x in args.qids.split(",") if x.strip()]

    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    run_dir = OUT_ROOT / args.run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    summary_rows = []
    for qid in qids:
        item = contexts[qid]
        question = item["question"]
        context = item["context"]
        base_rec = tiny_baseline.get(qid, {})

        for method in methods:
            out_file = run_dir / f"Q{qid}_{method}.json"
            if out_file.exists():
                res = read_json(out_file)
                print(f"[CACHE] Q{qid} {method} | logprobs={res.get('has_logprobs')} conf={res.get('token_confidence')}")
            else:
                print(f"[RUN]   Q{qid} {method} ...", flush=True)
                if method == "summary_backtracing":
                    res = run_summary_backtracing(
                        base_url,
                        model,
                        api_key,
                        question,
                        context,
                        request_logprobs=args.probe_logprobs,
                        interval=args.interval,
                    )
                elif method == "structured_backtracing":
                    res = run_structured_backtracing(
                        base_url,
                        model,
                        api_key,
                        question,
                        context,
                        request_logprobs=args.probe_logprobs,
                        interval=args.interval,
                    )
                else:
                    raise ValueError(f"Unknown method: {method}")

                res.update(
                    {
                        "query_id": qid,
                        "question": question,
                        "model": model,
                        "reference_answer": base_rec.get("reference_answer"),
                        "frozen_tinybert_verdict": {
                            "task_verdict": base_rec.get("task_verdict"),
                            "support_verdict": base_rec.get("support_verdict"),
                        },
                        "frozen_tinybert_answer": base_rec.get("answer"),
                    }
                )
                write_json(out_file, res)
                print(
                    f"[DONE]  Q{qid} {method} | latency={res['total_latency_ms']}ms "
                    f"| logprobs={res['has_logprobs']} conf={res['token_confidence']}",
                    flush=True,
                )
                if args.interval > 0:
                    time.sleep(args.interval)

            summary_rows.append(
                {
                    "query_id": qid,
                    "method": method,
                    "question": question,
                    "reference_answer": res.get("reference_answer"),
                    "frozen_tinybert_verdict": res.get("frozen_tinybert_verdict"),
                    "answer": res.get("answer"),
                    "has_logprobs": res.get("has_logprobs"),
                    "token_confidence": res.get("token_confidence"),
                    "total_latency_ms": res.get("total_latency_ms"),
                }
            )

    write_json(run_dir / "comparison_summary.json", summary_rows)
    print(f"\nSaved {len(summary_rows)} records to {run_dir / 'comparison_summary.json'}")


if __name__ == "__main__":
    main()
