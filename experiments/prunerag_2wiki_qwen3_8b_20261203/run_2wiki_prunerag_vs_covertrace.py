"""2WikiMultiHopQA (200 stratified queries) Pure Dense-Retrieval Comparison on SiliconFlow Qwen/Qwen3-8B.

Apples-to-apples comparison keeping retrieval 100% identical (passage-based MiniLM dense retrieval,
NO knowledge graph construction — matching original PruneRAG's passage-retrieval paradigm):
  1. naive      : Single-turn dense RAG (top_k=10)
  2. prunerag   : Faithful PruneRAG (confidence-only 2-way early pruning, adaptive decomposition,
                  entity-anchor fallback, plain-text summary bottom-up backtracing)
  3. covertrace : CoverTrace-RAG (v3) reasoning layer (coverage-aware structural gate,
                  structured witness cards, B0_root retention, symbolic temporal arithmetic)

Atomic per-query JSON checkpoints + built-in EM / F1 / SubEM / Gold-Recall / EFR / McNemar evaluation.
"""

import argparse
import asyncio
from collections import Counter, defaultdict
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import string
import sys
import time

from dotenv import load_dotenv
import numpy as np
from openai import APIConnectionError, APITimeoutError, AsyncOpenAI, OpenAI, RateLimitError
import torch
from transformers import AutoModel, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
EXP_DIR = Path(__file__).resolve().parent
DATA_DIR = EXP_DIR / "data"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def extract_json_block(text: str):
    if not text:
        return None
    s = text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.IGNORECASE)
    if m:
        s = m.group(1).strip()
    for cand in (s,):
        try:
            return json.loads(cand)
        except Exception:
            pass
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end > start:
        sub = s[start : end + 1]
        try:
            return json.loads(sub)
        except Exception:
            pass
    return None


# Exact Unified v3 CoverTrace prompts & helpers (100% identical to run_unified_prune_mini.py)
UNIFIED_DECOMPOSE_SYSTEM = """You are a query decomposition controller for a multi-hop RAG tree.
The single-turn retrieval attempt had low confidence or missing evidence. Decompose the question into 2 independent, atomic sub-queries targeting the two distinct entities, events, documents, or claims involved so each can be retrieved separately without context interference.

Output STRICT JSON:
{
  "decomposable": true or false,
  "sub_queries": ["atomic sub-query 1", "atomic sub-query 2"],
  "reasoning": "brief reason"
}

STRICT RULES:
1. Whenever the question involves two distinct events, actions, timepoints, documents, or entities to compare or combine (e.g., chronological order, cross-document consistency, comparison, or multi-hop entity bridging), set "decomposable": true and split into 2 self-contained sub-queries.
2. Make each sub-query self-contained with explicit entity names, source/document cues, and ask for exact facts, timestamps/dates, and status/outcomes.
3. Only set "decomposable": false if the question genuinely asks about a single indivisible atomic fact."""

UNIFIED_LEAF_EXTRACT_SYSTEM = """You are a leaf-node evidence extractor for Bottom-Up Backtracing.
Given ONE query and its retrieved Sources, extract concise structured evidence cards grounded strictly in the retrieved Sources.

Output STRICT JSON:
{
  "sub_query": "the query",
  "leaf_answer": "concise 1-2 sentence direct answer grounded strictly in Sources",
  "evidence_cards": [
    {
      "target_entity": "main entity, person, or organization",
      "claim_or_event": "exact fact, claim, or event witnessed in the source",
      "timestamp_or_source": "exact timestamp/date (e.g. YYYY-MM-DD HH:MM) or document/outlet name if present, else null",
      "status": "confirmed | reported | planned | declined | contrasting | unknown",
      "source_id": "integer source id from Sources table",
      "witness": "very short verbatim quote or exact paraphrase from that source"
    }
  ],
  "missing_info": "null if ALL parts of the query are explicitly witnessed in Sources; otherwise briefly state what event, document, date, or hop is missing",
  "fallback_entities": ["1-2 refined entity/topic keywords for fine-grained retrieval if missing_info is not null"]
}

Strict rules:
- Ground every card strictly in the provided Sources table; never invent facts or rely on outside knowledge.
- Distinguish clearly between confirmed/completed facts, planned/scheduled actions, and denied/declined outcomes.
- If the query requires TWO distinct facts, events, or sources and only ONE is witnessed in Sources, set missing_info to name the missing part."""

UNIFIED_ROOT_BACKTRACE_SYSTEM = """You are the root-node aggregator for CoverTrace Bottom-Up Backtracing.
You receive the original question, structured evidence cards from the Root retrieval (B0_root) and any isolated sub-query branches (B1, B2), plus optional verified symbolic temporal calculations.

Follow these strict rules:
1. Cross-check evidence cards across B0_root and all isolated branches (B1, B2) to ensure you match the exact target entities, events, sources, and statuses asked by the question.
2. For temporal-order or duration questions, rely directly on the verified timestamps and symbolic temporal calculations (if provided). Do not require a causal link when only chronological order is asked.
3. For multi-source comparison, consistency, or Yes/No questions, verify both sides from the evidence cards before stating your conclusion clearly.
4. Distinguish clearly between confirmed/completed outcomes vs planned/scheduled/alleged claims vs declined outcomes.
5. Only state that there is insufficient information if essential evidence is genuinely absent across ALL provided evidence cards (B0_root and branches); if the evidence cards support a clear answer, state it directly and concisely (1-3 sentences) citing branch/source IDs (e.g., [B0-S2], [B1-S0]).
6. Do NOT invent facts outside the provided evidence cards."""


def is_missing(val) -> bool:
    if val is None:
        return False
    s = str(val).strip().lower()
    return s not in ("", "null", "none", "n/a", "no")


def needs_multi_evidence(question: str) -> bool:
    q = f" {question.lower()} "
    markers = (
        " both ", " before ", " after ", " compared to ", " in contrast ",
        " consistent", " inconsistent", " differ", " different ",
        " more than ", " less than ", " between ", " earlier ", " later ",
        " how many days ", " how long ", " while ", " also ",
        " respectively", " separate article",
    )
    return any(m in q for m in markers)


def distinct_evidence_units(leaf_obj) -> int:
    if not isinstance(leaf_obj, dict):
        return 0
    cards = leaf_obj.get("evidence_cards") or []
    sids, tss = set(), set()
    for c in cards:
        if not isinstance(c, dict):
            continue
        sid = str(c.get("source_id") or "").strip()
        ts = str(c.get("timestamp_or_source") or "").strip()
        if sid and sid.lower() not in ("null", "none", "unknown"):
            sids.add(sid)
        if ts and ts.lower() not in ("null", "none", "unknown"):
            tss.add(ts)
    return max(len(sids), len(tss))


def parse_card_datetime(ts_str: str):
    if not ts_str:
        return None
    s = str(ts_str).strip().replace("_", " ").replace("T", " ")
    m = re.search(r"(\d{4})[-/]?(\d{2})[-/]?(\d{2})(?:\s+(\d{1,2}):(\d{2}))?", s)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hh = int(m.group(4)) if m.group(4) is not None else 0
    mm = int(m.group(5)) if m.group(5) is not None else 0
    try:
        return datetime(y, mo, d, hh, mm)
    except ValueError:
        return None


def compute_temporal_facts(payload: list[dict]) -> list[str]:
    events = []
    seen = set()
    for b in payload:
        bid = b.get("branch_id", "B")
        for key in ("leaf_result", "entity_fallback_result"):
            res = b.get(key)
            if not isinstance(res, dict):
                continue
            for idx, c in enumerate(res.get("evidence_cards") or []):
                if not isinstance(c, dict):
                    continue
                raw_ts = c.get("timestamp_or_source")
                dt = parse_card_datetime(raw_ts)
                if dt is None:
                    continue
                ev = str(c.get("claim_or_event") or "")[:90]
                sig = (dt.isoformat(), ev[:40])
                if sig in seen:
                    continue
                seen.add(sig)
                events.append((dt, f"{bid}-C{idx}", raw_ts, ev))
    events.sort(key=lambda x: x[0])
    facts = []
    for i in range(len(events)):
        for j in range(i + 1, min(len(events), i + 5)):
            dt1, id1, raw1, ev1 = events[i]
            dt2, id2, raw2, ev2 = events[j]
            delta = dt2 - dt1
            total_hours = delta.total_seconds() / 3600.0
            days = delta.days
            rem_hours = round((delta.total_seconds() - days * 86400) / 3600.0, 2)
            exact_days = round(total_hours / 24.0, 3)
            rel = "SAME TIMESTAMP" if total_hours == 0 else f"BEFORE ({exact_days} days = {days}d {rem_hours}h earlier)"
            facts.append(
                f"[{id1} @ {raw1} ({ev1})] vs [{id2} @ {raw2} ({ev2})]: {id1} is {rel} than {id2}."
            )
    return facts[:20]

# ---------------------------------------------------------------------------
# Prompts (Concise direct answer format shared across all 3 arms)
# ---------------------------------------------------------------------------
NAIVE_RAG_SYSTEM = """You are a retrieval-augmented question-answering assistant.
Given a question and retrieved passages, provide a concise, direct answer grounded ONLY in the retrieved passages.
Put the exact short answer (e.g., entity name, date, or Yes/No) clearly in the first sentence. Do not invent facts outside the passages."""

PRUNERAG_ROOT_JSON_SYSTEM = """You are a retrieval-augmented question-answering assistant.
Given a question and retrieved passages, provide a concise, direct answer grounded ONLY in the retrieved passages, and estimate your confidence (0.0 to 1.0) that the passages fully answer the question.
Put the exact short answer (e.g., entity name, date, or Yes/No) clearly in the first sentence.

Output STRICT JSON:
{
  "answer": "concise direct answer grounded only in the passages",
  "confidence": 0.0
}"""

PRUNERAG_LEAF_SUMMARY_JSON_SYSTEM = """You are an evidence summarization assistant for bottom-up backtracing.
Given a sub-query and retrieved passages, write a concise plain-text summary (2-4 sentences) of all facts relevant to the sub-query (including names, dates, relationships, and source IDs), and estimate your confidence (0.0 to 1.0) that the passages sufficiently answer the sub-query.

Output STRICT JSON:
{
  "plain_summary": "concise plain-text summary of relevant facts from the passages",
  "confidence": 0.0
}"""

PRUNERAG_DECOMPOSE_SYSTEM = """You are a query decomposition controller for a multi-hop RAG tree.
The initial retrieval answer had low confidence. Decide whether the question can be decomposed into 2 simpler atomic sub-queries, or if it cannot be further decomposed and should instead use fine-grained entity-level retrieval.

Output STRICT JSON:
{
  "decomposable": true or false,
  "sub_queries": ["sub-query 1", "sub-query 2"],
  "entity_anchors": ["entity 1", "entity 2"]
}"""

PRUNERAG_ENTITY_ANCHOR_SYSTEM = """Extract 1-3 specific entity names or concrete noun phrases from the query for fine-grained entity-level retrieval.
Output STRICT JSON:
{
  "entity_anchors": ["entity 1", "entity 2"]
}"""

PRUNERAG_BACKTRACE_AGG_SYSTEM = """You are the root aggregator for bottom-up backtracing.
Given the original question and the plain-text evidence summaries collected from the sub-query leaf nodes, synthesize a concise, direct final answer (1-2 sentences) grounded strictly in the provided summaries.
Put the exact short answer (e.g., entity name, date, or Yes/No) clearly in the first sentence. Do not invent facts outside the summaries."""

# CoverTrace v3 leaf prompt with identical verbalized confidence field (for APIs without logprobs)
COVERTRACE_LEAF_SYSTEM = UNIFIED_LEAF_EXTRACT_SYSTEM.replace(
    '  "fallback_entities": ["1-2 refined entity/topic keywords for fine-grained retrieval if missing_info is not null"]\n}',
    '  "fallback_entities": ["1-2 refined entity/topic keywords for fine-grained retrieval if missing_info is not null"],\n  "confidence": 0.0\n}',
)

COVERTRACE_ROOT_SYSTEM = (
    UNIFIED_ROOT_BACKTRACE_SYSTEM
    + "\n7. Put the exact short answer (e.g., entity name, date, or Yes/No) clearly in the first sentence."
)


# ---------------------------------------------------------------------------
# Dense Passage Retriever (Pure Passage-Level Cosine Search, No KG)
# ---------------------------------------------------------------------------
class DensePassageRetriever:
    def __init__(self, emb_profile: str = "sf_bge_m3"):
        load_dotenv(ROOT / ".env", encoding="utf-8-sig")
        self.emb_profile = emb_profile
        self.corpus = json.loads((DATA_DIR / "corpus_passages.json").read_text(encoding="utf-8"))
        self.emb_matrix = np.load(DATA_DIR / f"corpus_emb_{emb_profile}.npy")
        assert self.emb_matrix.shape[0] == len(self.corpus), "Corpus/embedding size mismatch"
        self._query_cache: dict[str, np.ndarray] = {}

        if emb_profile == "sf_bge_m3":
            self.sf_client = OpenAI(
                api_key=os.environ["SILICONFLOW_MODEL_API_KEY"],
                base_url=os.environ["SILICONFLOW_MODEL_BASE_URL"],
            )
            self.tokenizer = None
            self.model = None
        else:
            self.sf_client = None
            model_path = (
                os.environ["MINILM_EMBEDDING_MODEL_PATH"]
                if emb_profile == "minilm"
                else os.environ["EMBEDDING_MODEL_PATH"]
            )
            torch.set_num_threads(int(os.getenv("MINILM_CPU_THREADS", "4")))
            self.tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
            self.model = AutoModel.from_pretrained(model_path, local_files_only=True)
            self.model.eval()

    def _encode_query(self, text: str) -> np.ndarray:
        if text in self._query_cache:
            return self._query_cache[text]
        if self.emb_profile == "sf_bge_m3":
            for attempt in range(5):
                try:
                    resp = self.sf_client.embeddings.create(model="BAAI/bge-m3", input=[text[:4000]])
                    vec = np.array(resp.data[0].embedding, dtype=np.float32)
                    norm = float(np.linalg.norm(vec))
                    if norm > 1e-9:
                        vec = vec / norm
                    self._query_cache[text] = vec
                    return vec
                except Exception as e:
                    if attempt == 4:
                        raise
                    time.sleep(2 * (attempt + 1))
        with torch.inference_mode():
            inputs = self.tokenizer([text], padding=True, truncation=True, max_length=512, return_tensors="pt")
            out = self.model(**inputs).last_hidden_state
            if self.emb_profile == "minilm":
                mask = inputs["attention_mask"].unsqueeze(-1).float()
                v = (out * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
            else:
                v = out[:, 0]
            v = torch.nn.functional.normalize(v, p=2, dim=1)
            vec = v[0].cpu().float().numpy()
        self._query_cache[text] = vec
        return vec

    def retrieve(self, query: str, top_k: int = 10) -> dict:
        qvec = self._encode_query(query)
        scores = self.emb_matrix @ qvec
        k = min(top_k, len(self.corpus))
        top_idx = np.argpartition(-scores, k - 1)[:k]
        top_idx = top_idx[np.argsort(-scores[top_idx])]

        passages = []
        blocks = []
        for sid, idx in enumerate(top_idx):
            p = self.corpus[int(idx)]
            sc = float(scores[int(idx)])
            passages.append({"sid": sid, "pid": p["pid"], "title": p["title"], "score": round(sc, 4)})
            blocks.append(f"[S{sid}] Title: {p['title']}\n{p['text']}")
        return {
            "query": query,
            "passages": passages,
            "titles": [p["title"] for p in passages],
            "context": "\n\n".join(blocks),
        }


# ---------------------------------------------------------------------------
# SiliconFlow Async LLM Client
# ---------------------------------------------------------------------------
def _add_usage(acc: dict, usage: dict | None):
    if not isinstance(usage, dict):
        return
    acc["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
    acc["completion_tokens"] += int(usage.get("completion_tokens") or 0)


def _extract_confidence(obj, default: float = 0.5) -> float:
    if isinstance(obj, dict):
        val = obj.get("confidence")
        if val is not None:
            try:
                f = float(val)
                if f > 1.0 and f <= 100.0:
                    f = f / 100.0
                return max(0.0, min(1.0, f))
            except (TypeError, ValueError):
                pass
    return default


async def call_sf_chat(
    client: AsyncOpenAI,
    model: str,
    system_prompt: str,
    user_prompt: str,
    *,
    max_tokens: int = 512,
    enable_thinking: bool = False,
) -> dict:
    extra_body = {"enable_thinking": enable_thinking}
    for attempt in range(6):
        try:
            resp = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=max_tokens,
                extra_body=extra_body,
            )
            choice = resp.choices[0]
            content = (choice.message.content or "").strip()
            usage = None
            if resp.usage is not None:
                usage = {
                    "prompt_tokens": resp.usage.prompt_tokens,
                    "completion_tokens": resp.usage.completion_tokens,
                }
            return {"content": content, "usage": usage}
        except (RateLimitError, APIConnectionError, APITimeoutError) as e:
            wait = min(30, 2 * (attempt + 1))
            print(f"[RETRY {attempt+1}] {type(e).__name__}: sleeping {wait}s", flush=True)
            await asyncio.sleep(wait)
        except Exception as e:
            if attempt == 5:
                raise
            wait = min(20, 2 * (attempt + 1))
            print(f"[RETRY {attempt+1}] {type(e).__name__}: {e}; sleeping {wait}s", flush=True)
            await asyncio.sleep(wait)
    raise RuntimeError("Exhausted retries calling SiliconFlow API")


# ---------------------------------------------------------------------------
# Arm 1: Naive Single-Turn Dense RAG
# ---------------------------------------------------------------------------
async def run_one_naive(
    retriever: DensePassageRetriever,
    client: AsyncOpenAI,
    model: str,
    item: dict,
    *,
    root_top_k: int = 10,
    enable_thinking: bool = False,
) -> dict:
    t0 = time.monotonic()
    usage_acc = {"prompt_tokens": 0, "completion_tokens": 0}
    ret = retriever.retrieve(item["question"], top_k=root_top_k)
    res = await call_sf_chat(
        client,
        model,
        NAIVE_RAG_SYSTEM,
        f"Question:\n{item['question']}\n\nRetrieved Passages:\n{ret['context']}",
        max_tokens=256,
        enable_thinking=enable_thinking,
    )
    _add_usage(usage_acc, res["usage"])
    return {
        "qid": item["qid"],
        "orig_id": item["orig_id"],
        "question_type": item["question_type"],
        "question": item["question"],
        "golden_answers": item["golden_answers"],
        "gold_titles": item["gold_titles"],
        "arm": "naive",
        "early_pruned": True,
        "retrieval_calls": 1,
        "llm_calls": 1,
        "retrieved_titles": sorted(set(ret["titles"])),
        "answer": res["content"],
        "usage": usage_acc,
        "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
    }


# ---------------------------------------------------------------------------
# Arm 2: Faithful PruneRAG (Confidence-Only 2-Way Pruning + Plain-Text Backtracing)
# ---------------------------------------------------------------------------
async def run_one_prunerag(
    retriever: DensePassageRetriever,
    client: AsyncOpenAI,
    model: str,
    item: dict,
    *,
    conf_threshold: float = 0.85,
    root_top_k: int = 10,
    sub_top_k: int = 5,
    enable_thinking: bool = False,
) -> dict:
    t0 = time.monotonic()
    question = item["question"]
    usage_acc = {"prompt_tokens": 0, "completion_tokens": 0}
    retrieved_titles = set()
    retrieval_calls = 1
    llm_calls = 0

    root_ret = retriever.retrieve(question, top_k=root_top_k)
    retrieved_titles.update(root_ret["titles"])

    root_res = await call_sf_chat(
        client,
        model,
        PRUNERAG_ROOT_JSON_SYSTEM,
        f"Question:\n{question}\n\nRetrieved Passages:\n{root_ret['context']}",
        max_tokens=384,
        enable_thinking=enable_thinking,
    )
    llm_calls += 1
    _add_usage(usage_acc, root_res["usage"])
    root_obj = extract_json_block(root_res["content"])
    root_ans = (
        str(root_obj.get("answer")).strip()
        if isinstance(root_obj, dict) and root_obj.get("answer")
        else root_res["content"]
    )
    root_conf = _extract_confidence(root_obj, default=0.5)

    # PruneRAG Confidence-Only 2-Way Early Pruning
    if root_conf >= conf_threshold:
        return {
            "qid": item["qid"],
            "orig_id": item["orig_id"],
            "question_type": item["question_type"],
            "question": question,
            "golden_answers": item["golden_answers"],
            "gold_titles": item["gold_titles"],
            "arm": "prunerag",
            "early_pruned": True,
            "root_confidence": root_conf,
            "retrieval_calls": retrieval_calls,
            "llm_calls": llm_calls,
            "retrieved_titles": sorted(retrieved_titles),
            "branches": [],
            "answer": root_ans,
            "usage": usage_acc,
            "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
        }

    # Adaptive Query Decomposition
    dec_res = await call_sf_chat(
        client,
        model,
        PRUNERAG_DECOMPOSE_SYSTEM,
        f"Question:\n{question}\n\nInitial Low-Confidence Answer:\n{root_ans}",
        max_tokens=384,
        enable_thinking=enable_thinking,
    )
    llm_calls += 1
    _add_usage(usage_acc, dec_res["usage"])
    dec_obj = extract_json_block(dec_res["content"])
    sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
    branches = []

    if isinstance(dec_obj, dict) and dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
        for idx, sq in enumerate(sub_queries[:2], start=1):
            sq = str(sq).strip()
            ret = retriever.retrieve(sq, top_k=sub_top_k)
            retrieval_calls += 1
            retrieved_titles.update(ret["titles"])

            leaf_res = await call_sf_chat(
                client,
                model,
                PRUNERAG_LEAF_SUMMARY_JSON_SYSTEM,
                f"Sub-query:\n{sq}\n\nRetrieved Passages:\n{ret['context']}",
                max_tokens=384,
                enable_thinking=enable_thinking,
            )
            llm_calls += 1
            _add_usage(usage_acc, leaf_res["usage"])
            leaf_obj = extract_json_block(leaf_res["content"])
            plain_sum = (
                str(leaf_obj.get("plain_summary")).strip()
                if isinstance(leaf_obj, dict) and leaf_obj.get("plain_summary")
                else leaf_res["content"]
            )
            leaf_conf = _extract_confidence(leaf_obj, default=0.5)
            branch_rec = {
                "branch_id": f"B{idx}",
                "sub_query": sq,
                "leaf_confidence": leaf_conf,
                "plain_summary": plain_sum,
                "entity_fallback_used": False,
            }

            if leaf_conf < conf_threshold:
                ent_res = await call_sf_chat(
                    client,
                    model,
                    PRUNERAG_ENTITY_ANCHOR_SYSTEM,
                    f"Sub-query:\n{sq}",
                    max_tokens=192,
                    enable_thinking=enable_thinking,
                )
                llm_calls += 1
                _add_usage(usage_acc, ent_res["usage"])
                ent_obj = extract_json_block(ent_res["content"])
                anchors = ent_obj.get("entity_anchors") if isinstance(ent_obj, dict) else None
                if isinstance(anchors, list) and anchors:
                    anchor_query = " ".join(str(a).strip() for a in anchors[:3] if str(a).strip())
                    if anchor_query:
                        fb_ret = retriever.retrieve(anchor_query, top_k=sub_top_k)
                        retrieval_calls += 1
                        retrieved_titles.update(fb_ret["titles"])
                        fb_res = await call_sf_chat(
                            client,
                            model,
                            PRUNERAG_LEAF_SUMMARY_JSON_SYSTEM,
                            f"Sub-query:\n{sq}\n\nEntity-Focused Passages:\n{fb_ret['context']}",
                            max_tokens=384,
                            enable_thinking=enable_thinking,
                        )
                        llm_calls += 1
                        _add_usage(usage_acc, fb_res["usage"])
                        fb_obj = extract_json_block(fb_res["content"])
                        fb_sum = (
                            str(fb_obj.get("plain_summary")).strip()
                            if isinstance(fb_obj, dict) and fb_obj.get("plain_summary")
                            else fb_res["content"]
                        )
                        branch_rec["entity_fallback_used"] = True
                        branch_rec["fallback_anchors"] = anchors[:3]
                        branch_rec["fallback_summary"] = fb_sum
            branches.append(branch_rec)
    else:
        anchors = dec_obj.get("entity_anchors") if isinstance(dec_obj, dict) else None
        if isinstance(anchors, list) and anchors:
            anchor_query = " ".join(str(a).strip() for a in anchors[:3] if str(a).strip())
            if anchor_query:
                fb_ret = retriever.retrieve(anchor_query, top_k=sub_top_k)
                retrieval_calls += 1
                retrieved_titles.update(fb_ret["titles"])
                fb_res = await call_sf_chat(
                    client,
                    model,
                    PRUNERAG_LEAF_SUMMARY_JSON_SYSTEM,
                    f"Query:\n{question}\n\nEntity-Focused Passages:\n{fb_ret['context']}",
                    max_tokens=384,
                    enable_thinking=enable_thinking,
                )
                llm_calls += 1
                _add_usage(usage_acc, fb_res["usage"])
                fb_obj = extract_json_block(fb_res["content"])
                fb_sum = (
                    str(fb_obj.get("plain_summary")).strip()
                    if isinstance(fb_obj, dict) and fb_obj.get("plain_summary")
                    else fb_res["content"]
                )
                branches.append(
                    {
                        "branch_id": "B_ENT",
                        "sub_query": question,
                        "plain_summary": fb_sum,
                        "entity_fallback_used": True,
                    }
                )

    summary_blocks = []
    for b in branches:
        txt = b["plain_summary"]
        if b.get("entity_fallback_used") and "fallback_summary" in b:
            txt += "\n[Entity-Level Evidence] " + b["fallback_summary"]
        summary_blocks.append(f"[{b['branch_id']}] Sub-query: {b['sub_query']}\nSummary: {txt}")
    if not summary_blocks:
        summary_blocks.append(f"[Root] Summary: {root_ans}")

    agg_res = await call_sf_chat(
        client,
        model,
        PRUNERAG_BACKTRACE_AGG_SYSTEM,
        f"Original Question:\n{question}\n\nLeaf Summaries:\n" + "\n\n".join(summary_blocks),
        max_tokens=256,
        enable_thinking=enable_thinking,
    )
    llm_calls += 1
    _add_usage(usage_acc, agg_res["usage"])

    return {
        "qid": item["qid"],
        "orig_id": item["orig_id"],
        "question_type": item["question_type"],
        "question": question,
        "golden_answers": item["golden_answers"],
        "gold_titles": item["gold_titles"],
        "arm": "prunerag",
        "early_pruned": False,
        "root_confidence": root_conf,
        "retrieval_calls": retrieval_calls,
        "llm_calls": llm_calls,
        "retrieved_titles": sorted(retrieved_titles),
        "decomposition": dec_obj,
        "branches": branches,
        "answer": agg_res["content"],
        "usage": usage_acc,
        "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
    }


# ---------------------------------------------------------------------------
# Arm 3: CoverTrace-RAG (v3) Reasoning Layer on Identical Dense Retrieval
# ---------------------------------------------------------------------------
async def run_one_covertrace(
    retriever: DensePassageRetriever,
    client: AsyncOpenAI,
    model: str,
    item: dict,
    *,
    conf_threshold: float = 0.85,
    root_top_k: int = 10,
    sub_top_k: int = 5,
    enable_thinking: bool = False,
) -> dict:
    t0 = time.monotonic()
    question = item["question"]
    usage_acc = {"prompt_tokens": 0, "completion_tokens": 0}
    retrieved_titles = set()
    retrieval_calls = 1
    llm_calls = 0

    root_ret = retriever.retrieve(question, top_k=root_top_k)
    retrieved_titles.update(root_ret["titles"])

    root_leaf = await call_sf_chat(
        client,
        model,
        COVERTRACE_LEAF_SYSTEM,
        f"Query:\n{question}\n\nRetrieved Sources:\n{root_ret['context']}",
        max_tokens=1024,
        enable_thinking=enable_thinking,
    )
    llm_calls += 1
    _add_usage(usage_acc, root_leaf["usage"])
    root_leaf_obj = extract_json_block(root_leaf["content"])

    root_conf = _extract_confidence(root_leaf_obj, default=0.5)
    root_missing = is_missing(root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else "parse_error")
    has_cards = bool(isinstance(root_leaf_obj, dict) and root_leaf_obj.get("evidence_cards"))
    multi_q = needs_multi_evidence(question)
    n_distinct = distinct_evidence_units(root_leaf_obj)
    cov_ok = (n_distinct >= 2) if multi_q else has_cards

    # CoverTrace Coverage-Aware Structural Early-Pruning Gate
    if root_conf >= conf_threshold and not root_missing and cov_ok:
        early_payload = [{"branch_id": "B0_root", "sub_query": question, "leaf_result": root_leaf_obj}]
        tfacts = compute_temporal_facts(early_payload)
        user_msg = (
            f"Original Question:\n{question}\n\n"
            f"Evidence Cards (Root Early-Pruned):\n{json.dumps(early_payload, ensure_ascii=False, indent=2)}"
        )
        if tfacts:
            user_msg += f"\n\nVerified Symbolic Temporal Arithmetic:\n{json.dumps(tfacts, ensure_ascii=False, indent=2)}"
        agg_res = await call_sf_chat(
            client,
            model,
            COVERTRACE_ROOT_SYSTEM,
            user_msg,
            max_tokens=256,
            enable_thinking=enable_thinking,
        )
        llm_calls += 1
        _add_usage(usage_acc, agg_res["usage"])
        return {
            "qid": item["qid"],
            "orig_id": item["orig_id"],
            "question_type": item["question_type"],
            "question": question,
            "golden_answers": item["golden_answers"],
            "gold_titles": item["gold_titles"],
            "arm": "covertrace",
            "early_pruned": True,
            "root_confidence": root_conf,
            "root_missing": root_missing,
            "distinct_units": n_distinct,
            "retrieval_calls": retrieval_calls,
            "llm_calls": llm_calls,
            "retrieved_titles": sorted(retrieved_titles),
            "branches": [],
            "answer": agg_res["content"],
            "usage": usage_acc,
            "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
        }

    # Adaptive Query Decomposition
    missing_hint = root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else "low confidence"
    dec_res = await call_sf_chat(
        client,
        model,
        UNIFIED_DECOMPOSE_SYSTEM,
        f"Question:\n{question}\n\nInitial Attempt Missing Info:\n{missing_hint}",
        max_tokens=384,
        enable_thinking=enable_thinking,
    )
    llm_calls += 1
    _add_usage(usage_acc, dec_res["usage"])
    dec_obj = extract_json_block(dec_res["content"])
    sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
    branches = []

    if isinstance(dec_obj, dict) and dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
        for idx, sq in enumerate(sub_queries[:2], start=1):
            sq = str(sq).strip()
            ret = retriever.retrieve(sq, top_k=sub_top_k)
            retrieval_calls += 1
            retrieved_titles.update(ret["titles"])

            leaf_res = await call_sf_chat(
                client,
                model,
                COVERTRACE_LEAF_SYSTEM,
                f"Sub-query:\n{sq}\n\nRetrieved Sources:\n{ret['context']}",
                max_tokens=1024,
                enable_thinking=enable_thinking,
            )
            llm_calls += 1
            _add_usage(usage_acc, leaf_res["usage"])
            leaf_obj = extract_json_block(leaf_res["content"])
            b_conf = _extract_confidence(leaf_obj, default=0.5)
            branch_rec = {
                "branch_id": f"B{idx}",
                "sub_query": sq,
                "leaf_confidence": b_conf,
                "leaf_result": leaf_obj,
                "entity_fallback_used": False,
            }
            b_missing = is_missing(leaf_obj.get("missing_info") if isinstance(leaf_obj, dict) else None)
            fb_ents = leaf_obj.get("fallback_entities") if isinstance(leaf_obj, dict) else None
            if b_missing and isinstance(fb_ents, list) and fb_ents and b_conf < conf_threshold:
                anchor_query = " ".join(str(e).strip() for e in fb_ents[:3] if str(e).strip())
                if anchor_query:
                    fb_ret = retriever.retrieve(anchor_query, top_k=sub_top_k)
                    retrieval_calls += 1
                    retrieved_titles.update(fb_ret["titles"])
                    fb_leaf = await call_sf_chat(
                        client,
                        model,
                        COVERTRACE_LEAF_SYSTEM,
                        f"Sub-query:\n{sq}\n\nEntity-Focused Retrieved Sources:\n{fb_ret['context']}",
                        max_tokens=1024,
                        enable_thinking=enable_thinking,
                    )
                    llm_calls += 1
                    _add_usage(usage_acc, fb_leaf["usage"])
                    branch_rec["entity_fallback_used"] = True
                    branch_rec["fallback_entities"] = fb_ents[:3]
                    branch_rec["fallback_result"] = extract_json_block(fb_leaf["content"])
            branches.append(branch_rec)
    else:
        fb_ents = root_leaf_obj.get("fallback_entities") if isinstance(root_leaf_obj, dict) else None
        if isinstance(fb_ents, list) and fb_ents:
            anchor_query = " ".join(str(e).strip() for e in fb_ents[:3] if str(e).strip())
            if anchor_query:
                fb_ret = retriever.retrieve(anchor_query, top_k=sub_top_k)
                retrieval_calls += 1
                retrieved_titles.update(fb_ret["titles"])
                fb_leaf = await call_sf_chat(
                    client,
                    model,
                    COVERTRACE_LEAF_SYSTEM,
                    f"Query:\n{question}\n\nEntity-Focused Retrieved Sources:\n{fb_ret['context']}",
                    max_tokens=1024,
                    enable_thinking=enable_thinking,
                )
                llm_calls += 1
                _add_usage(usage_acc, fb_leaf["usage"])
                fb_obj = extract_json_block(fb_leaf["content"])
                branches.append(
                    {
                        "branch_id": "B_ENT",
                        "sub_query": question,
                        "leaf_confidence": _extract_confidence(fb_obj, default=0.5),
                        "leaf_result": fb_obj,
                        "entity_fallback_used": True,
                    }
                )

    # Step 3: Bottom-up backtracing ALWAYS retaining B0_root + isolated branches + symbolic temporal facts
    payload = [
        {"branch_id": "B0_root", "sub_query": question, "leaf_confidence": root_conf, "leaf_result": root_leaf_obj}
    ]
    for b in branches:
        entry = {
            "branch_id": b["branch_id"],
            "sub_query": b["sub_query"],
            "leaf_confidence": b["leaf_confidence"],
            "leaf_result": b["leaf_result"],
        }
        if b.get("entity_fallback_used") and "fallback_result" in b:
            entry["entity_fallback_result"] = b["fallback_result"]
        payload.append(entry)

    tfacts = compute_temporal_facts(payload)
    user_msg = (
        f"Original Question:\n{question}\n\n"
        f"Evidence Cards (B0_root + Isolated Branches):\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )
    if tfacts:
        user_msg += f"\n\nVerified Symbolic Temporal Arithmetic:\n{json.dumps(tfacts, ensure_ascii=False, indent=2)}"

    agg_res = await call_sf_chat(
        client,
        model,
        COVERTRACE_ROOT_SYSTEM,
        user_msg,
        max_tokens=256,
        enable_thinking=enable_thinking,
    )
    llm_calls += 1
    _add_usage(usage_acc, agg_res["usage"])

    return {
        "qid": item["qid"],
        "orig_id": item["orig_id"],
        "question_type": item["question_type"],
        "question": question,
        "golden_answers": item["golden_answers"],
        "gold_titles": item["gold_titles"],
        "arm": "covertrace",
        "early_pruned": False,
        "root_confidence": root_conf,
        "root_missing": root_missing,
        "distinct_units": n_distinct,
        "retrieval_calls": retrieval_calls,
        "llm_calls": llm_calls,
        "retrieved_titles": sorted(retrieved_titles),
        "decomposition": dec_obj,
        "branches": branches,
        "answer": agg_res["content"],
        "usage": usage_acc,
        "total_latency_ms": round((time.monotonic() - t0) * 1000, 1),
    }


# ---------------------------------------------------------------------------
# Standard Multi-Hop QA & PruneRAG Metrics (EM, F1, SubEM, Gold Recall, EFR, McNemar)
# ---------------------------------------------------------------------------
def normalize_answer(s: str) -> str:
    s = str(s or "").lower()
    s = "".join(ch for ch in s if ch not in set(string.punctuation))
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    return " ".join(s.split())


def score_prediction(pred: str, golds: list[str]) -> dict:
    norm_pred = normalize_answer(pred)
    # Also check first sentence for cleaner EM/F1 on generative answers
    first_sent = re.split(r"(?<=[.!?])\s+|\n", str(pred or "").strip())[0]
    norm_first = normalize_answer(first_sent)

    best_em = 0.0
    best_f1 = 0.0
    best_subem = 0.0
    for g in golds:
        norm_g = normalize_answer(g)
        if not norm_g:
            continue
        if norm_pred == norm_g or norm_first == norm_g:
            best_em = 1.0
        # Substring match with word boundary safety
        if re.search(rf"(?<!\w){re.escape(norm_g)}(?!\w)", norm_pred):
            best_subem = 1.0
        for cand in (norm_pred, norm_first):
            ptoks = cand.split()
            gtoks = norm_g.split()
            common = Counter(ptoks) & Counter(gtoks)
            n_same = sum(common.values())
            if n_same > 0:
                prec = n_same / len(ptoks)
                rec = n_same / len(gtoks)
                f1 = 2 * prec * rec / (prec + rec)
                best_f1 = max(best_f1, f1)
    return {"em": best_em, "f1": best_f1, "subem": best_subem}


def exact_mcnemar_p(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n) * 2.0
    return min(1.0, p)


def summarize_arm(records: list[dict]) -> dict:
    n = len(records)
    if n == 0:
        return {}
    by_type = defaultdict(list)
    all_gold_hits = 0
    all_gold_correct = 0
    for r in records:
        sc = score_prediction(r.get("answer", ""), r.get("golden_answers") or [])
        r["_score"] = sc
        g_titles = set(r.get("gold_titles") or [])
        r_titles = set(r.get("retrieved_titles") or [])
        all_gold = bool(g_titles) and g_titles.issubset(r_titles)
        r["_all_gold"] = all_gold
        if all_gold:
            all_gold_hits += 1
            if sc["subem"] >= 1.0:
                all_gold_correct += 1
        by_type[r["question_type"]].append(r)

    efr = 1.0 - (all_gold_correct / all_gold_hits) if all_gold_hits else None
    type_stats = {}
    for t, rows in sorted(by_type.items()):
        type_stats[t] = {
            "n": len(rows),
            "subem": round(100.0 * sum(x["_score"]["subem"] for x in rows) / len(rows), 2),
            "f1": round(100.0 * sum(x["_score"]["f1"] for x in rows) / len(rows), 2),
            "em": round(100.0 * sum(x["_score"]["em"] for x in rows) / len(rows), 2),
            "gold_recall": round(100.0 * sum(1 for x in rows if x["_all_gold"]) / len(rows), 2),
        }

    return {
        "n": n,
        "subem": round(100.0 * sum(r["_score"]["subem"] for r in records) / n, 2),
        "f1": round(100.0 * sum(r["_score"]["f1"] for r in records) / n, 2),
        "em": round(100.0 * sum(r["_score"]["em"] for r in records) / n, 2),
        "gold_recall": round(100.0 * all_gold_hits / n, 2),
        "efr": round(100.0 * efr, 2) if efr is not None else None,
        "early_pruned_rate": round(100.0 * sum(1 for r in records if r.get("early_pruned")) / n, 2),
        "avg_retrieval_calls": round(sum(r.get("retrieval_calls", 0) for r in records) / n, 2),
        "avg_llm_calls": round(sum(r.get("llm_calls", 0) for r in records) / n, 2),
        "avg_prompt_tokens": round(sum((r.get("usage") or {}).get("prompt_tokens", 0) for r in records) / n, 1),
        "avg_completion_tokens": round(sum((r.get("usage") or {}).get("completion_tokens", 0) for r in records) / n, 1),
        "avg_latency_ms": round(sum(r.get("total_latency_ms", 0) for r in records) / n, 1),
        "by_type": type_stats,
    }


async def run_arm(
    arm: str,
    items: list[dict],
    retriever: DensePassageRetriever,
    client: AsyncOpenAI,
    model: str,
    concurrency: int,
    enable_thinking: bool,
) -> list[dict]:
    out_dir = EXP_DIR / "runs" / arm
    out_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(max(1, concurrency))
    pending = []
    done = 0
    for idx, it in enumerate(items, 1):
        qf = out_dir / f"Q{it['qid']}.json"
        if qf.exists():
            done += 1
        else:
            pending.append((idx, it, qf))

    print(
        f"[2WIKI-{arm}] model={model} | total={len(items)} | done={done} | pending={len(pending)} | conc={concurrency}",
        flush=True,
    )

    async def _worker(idx, it, qf):
        nonlocal done
        async with sem:
            if arm == "naive":
                rec = await run_one_naive(retriever, client, model, it, enable_thinking=enable_thinking)
            elif arm == "prunerag":
                rec = await run_one_prunerag(retriever, client, model, it, enable_thinking=enable_thinking)
            else:
                rec = await run_one_covertrace(retriever, client, model, it, enable_thinking=enable_thinking)
            write_json(qf, rec)
            done += 1
            sc = score_prediction(rec["answer"], it["golden_answers"])
            if done % 10 == 0 or len(items) <= 10 or done == len(items):
                print(
                    f"[{arm} {done}/{len(items)}] Q{it['qid']} ({it['question_type']}) "
                    f"| subem={int(sc['subem'])} f1={sc['f1']:.2f} | pruned={rec['early_pruned']} "
                    f"| RN={rec['retrieval_calls']} LLM={rec['llm_calls']} | {rec['total_latency_ms']}ms",
                    flush=True,
                )

    if pending:
        await asyncio.gather(*(_worker(idx, it, qf) for idx, it, qf in pending))

    return [read_json(out_dir / f"Q{it['qid']}.json") for it in items]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="naive,prunerag,covertrace")
    ap.add_argument("--emb", choices=("sf_bge_m3", "minilm", "bge_m3"), default="sf_bge_m3")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=0)
    args = ap.parse_args()

    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    api_key = os.environ.get("SILICONFLOW_MODEL_API_KEY", "").strip()
    base_url = os.environ.get("SILICONFLOW_MODEL_BASE_URL", "https://api.siliconflow.cn/v1").strip()
    model = os.environ.get("SILICONFLOW_MODEL_NAME", "Qwen/Qwen3-8B").strip()
    conc = args.concurrency or int(os.environ.get("SILICONFLOW_LLM_MAX_ASYNC", "4"))
    enable_thinking = os.environ.get("SILICONFLOW_ENABLE_THINKING", "false").strip().lower() in ("1", "true", "yes")
    if not api_key:
        raise RuntimeError("SILICONFLOW_MODEL_API_KEY is empty in .env")

    items = json.loads((DATA_DIR / "queries_200.json").read_text(encoding="utf-8"))
    if args.limit > 0:
        items = items[: args.limit]

    retriever = DensePassageRetriever(emb_profile=args.emb)
    client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    arm_list = [a.strip() for a in args.arms.split(",") if a.strip()]
    all_records = {}
    summary = {"model": model, "embedding": args.emb, "n": len(items), "arms": {}, "paired_tests": {}}
    for arm in arm_list:
        recs = await run_arm(arm, items, retriever, client, model, conc, enable_thinking)
        all_records[arm] = recs
        summary["arms"][arm] = summarize_arm(recs)

    # Paired McNemar tests on SubEM
    for a, b in (("covertrace", "prunerag"), ("covertrace", "naive"), ("prunerag", "naive")):
        if a in all_records and b in all_records:
            wins_a = wins_b = 0
            for ra, rb in zip(all_records[a], all_records[b]):
                sa = ra["_score"]["subem"] >= 1.0
                sb = rb["_score"]["subem"] >= 1.0
                if sa and not sb:
                    wins_a += 1
                elif sb and not sa:
                    wins_b += 1
            summary["paired_tests"][f"{a}_vs_{b}"] = {
                f"{a}_wins": wins_a,
                f"{b}_wins": wins_b,
                "mcnemar_p": round(exact_mcnemar_p(wins_a, wins_b), 6),
            }

    out_sum = EXP_DIR / f"summary_n{len(items)}_{args.emb}.json"
    write_json(out_sum, summary)
    print("\n================ FINAL SUMMARY ================", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
