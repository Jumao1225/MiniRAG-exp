"""Proposed Method: GraphGate-RAG v4 (Submodular Graph Coverage + 3-Way Graph-Evidence Gate + Verified Event-Witness Backtracing).

Key differentiations from PruneRAG:
1. Graph-Topology Retrieval: De-hubbed Submodular Edge Coverage (mini_submodular_edge_coverage=True) +
   context-level graph support metadata (entities matched, sources retrieved).
2. 3-Way Graph-Evidence Gate (ZERO reliance on uncalibrated token logprobs!):
   - ACCEPT (Direct Fast Path): When grounded witness cards cover all required slots without needing
     multi-card temporal arithmetic, directly emit the verified leaf answer (eliminates redundant 2nd
     aggregation LLM call and cuts single-hop latency).
   - ABSTAIN-PRUNE (Negative Pruning): When deterministic grounding verification finds 0 valid witness
     cards and the retrieved graph context has no witness for the asked event/fact (with no unseen bridge
     entity), immediately abstain at RN=1 instead of blindly expanding (fixes PruneRAG's Null-query collapse).
   - GAP-TARGETED EXPAND: Only expands when partial evidence is grounded or a specific uncovered slot/hop
     is identified, issuing a 1-way gap query when one side is already witnessed in B0_root (falling back
     to 2-way only when both sides are uncovered).
3. Verified Typed Event-Witness Cards + Symbolic Temporal Verifier:
   - Deterministic grounding filter verifies source_id existence and witness lexical overlap before gating.
   - Root-Preserving Backtracing (B0_root + gap branches) + deterministic symbolic temporal arithmetic.
"""

import argparse
import asyncio
import csv
import json
import os
from pathlib import Path
import re
import sys
import time
from unittest.mock import patch

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
LARGE_EXP = ROOT / "experiments/large_graph_small_infer_20261127"
PROTO_DIR = ROOT / "experiments/structured_backtracing_prototype"
EXP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))
sys.path.insert(0, str(LARGE_EXP))
sys.path.insert(0, str(PROTO_DIR))

os.environ["LLM_PROFILE"] = "qwen"

from minirag import operate
from model_config import create_rag
from run_experiment import (
    LIHUA_INDEX,
    LIHUA_QSET,
    call_qwen_chat_async,
    indexed_edge_vote,
    load_qwen_config,
    qwen_retrieve,
)
from run_prototype import extract_json_block, read_json, write_json
from run_unified_prune_mini import (
    UNIFIED_DECOMPOSE_SYSTEM,
    UNIFIED_ROOT_BACKTRACE_SYSTEM,
    compute_temporal_facts,
    is_missing,
    needs_multi_evidence,
)

SMALL_INDEX = ROOT / "LiHua-World-qwen3b-minilm"

# ---------------------------------------------------------------------------
# GraphGate-RAG v4 Prompts (Event-Witness + 3-Way Gate Signals)
# ---------------------------------------------------------------------------
GRAPHGATE_LEAF_SYSTEM = """You are a grounded evidence-card extractor for GraphGate-RAG.
Given a query and the retrieved Entities + Sources table, extract ONLY verifiable evidence cards strictly witnessed in the Sources table.

Output STRICT JSON:
{
  "evidence_status": "sufficient | partial | absent",
  "leaf_answer": "concise 1-2 sentence direct answer if sufficient; if absent, explicitly state that the provided records do not contain this information",
  "evidence_cards": [
    {
      "target_entity": "main person, object, or organization",
      "claim_or_event": "exact fact, claim, or event explicitly witnessed in the source",
      "timestamp_or_source": "exact timestamp/date (e.g. YYYY-MM-DD HH:MM) or document name if present, else null",
      "status": "confirmed | reported | planned | declined | contrasting | unknown",
      "source_id": "integer source id from Sources table (e.g. 0)",
      "witness": "short verbatim quote or exact factual span from that source"
    }
  ],
  "missing_info": "null if ALL parts of the query are explicitly witnessed; otherwise briefly name the exact missing fact, event, or comparison target",
  "gap_query": "null if sufficient or absent; if partial, write ONE focused sub-query targeting ONLY the single missing fact/event/entity",
  "fallback_entities": ["0-2 concrete entity names not yet well-covered in Sources if partial"]
}

Strict rules:
1. Ground every card strictly in the provided Sources table; never invent facts, dates, or source IDs.
2. Distinguish clearly between confirmed/completed facts, planned/scheduled actions, and declined outcomes.
3. Whenever ANY source in the Sources table mentions a relevant entity, event, or partial fact needed for the question, extract it into evidence_cards (even if only one side of a multi-hop/comparison question is present, in which case set evidence_status="partial" and fill gap_query).
4. Set evidence_status="absent" and evidence_cards=[] ONLY when NONE of the retrieved Sources contain relevant facts about the specific event or attribute asked by the question."""

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "had",
    "was", "were", "are", "is", "not", "but", "they", "their", "them", "she",
    "her", "his", "him", "you", "your", "about", "into", "over", "after",
    "before", "when", "what", "where", "which", "who", "how", "does", "did",
    "will", "would", "could", "should", "can", "may", "might", "been", "being",
}


def parse_sources_table(context: str) -> dict[str, str]:
    """Extract {source_id_str: raw_line_text} from MiniRAG's -----Sources----- section."""
    if not context or "-----Sources-----" not in context:
        return {}
    sources_part = context.split("-----Sources-----", 1)[1]
    sources_map = {}
    cur_id = None
    cur_lines = []
    for line in sources_part.splitlines():
        m = re.match(r"^\s*\"?(\d+)\"?\s*,\s*(.*)$", line)
        if m:
            if cur_id is not None:
                sources_map[cur_id] = "\n".join(cur_lines)
            cur_id = m.group(1)
            cur_lines = [m.group(2)]
        elif cur_id is not None:
            if line.strip().startswith("```"):
                continue
            cur_lines.append(line)
    if cur_id is not None:
        sources_map[cur_id] = "\n".join(cur_lines)
    return sources_map


def tokenize_content_words(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9]{3,}", (text or "").lower())
    return {t for t in toks if t not in STOPWORDS}


def verify_and_filter_cards(leaf_obj: dict, context: str) -> tuple[list[dict], int]:
    """Deterministic zero-LLM grounding filter: verify source_id exists and witness is grounded."""
    if not isinstance(leaf_obj, dict):
        return [], 0
    cards = leaf_obj.get("evidence_cards")
    if not isinstance(cards, list) or not cards:
        return [], 0

    sources_map = parse_sources_table(context)
    ctx_lower = (context or "").lower()
    verified = []
    dropped = 0

    for c in cards:
        if not isinstance(c, dict):
            dropped += 1
            continue
        raw_sid = str(c.get("source_id") if c.get("source_id") is not None else "").strip()
        m_sid = re.search(r"\d+", raw_sid)
        sid = m_sid.group(0) if m_sid else ""
        witness = str(c.get("witness") or "").strip()
        claim = str(c.get("claim_or_event") or "").strip()

        if not witness and not claim:
            dropped += 1
            continue

        # Check 1: source_id must exist in retrieved Sources table (if Sources table is non-empty)
        if sources_map:
            if not sid or sid not in sources_map:
                dropped += 1
                continue
            src_text = sources_map[sid].lower()
        else:
            src_text = ctx_lower

        # Check 2: lexical grounding of witness/claim against the cited source
        w_toks = tokenize_content_words(witness) or tokenize_content_words(claim)
        if w_toks:
            s_toks = tokenize_content_words(src_text)
            overlap = len(w_toks & s_toks) / max(1, len(w_toks))
            if overlap < 0.2:
                dropped += 1
                continue

        c_clean = dict(c)
        c_clean["source_id"] = sid if sid else raw_sid
        verified.append(c_clean)

    return verified, dropped


def count_distinct_verified_units(cards: list[dict]) -> int:
    sids, tss = set(), set()
    for c in cards:
        sid = str(c.get("source_id") or "").strip()
        ts = str(c.get("timestamp_or_source") or "").strip()
        if sid and sid.lower() not in ("null", "none", "unknown"):
            sids.add(sid)
        if ts and ts.lower() not in ("null", "none", "unknown"):
            tss.add(ts)
    return max(len(sids), len(tss))


def extract_graph_meta(context: str, query_entities: list[str]) -> dict:
    sources_map = parse_sources_table(context)
    ent_section = ""
    if context and "-----Entities-----" in context:
        ent_section = context.split("-----Entities-----", 1)[1].split("-----Sources-----", 1)[0]
    ent_lower = ent_section.lower()
    matched = sum(1 for e in query_entities if e and e.lower() in ent_lower)
    ratio = round(matched / max(1, len(query_entities)), 3) if query_entities else 0.0
    return {
        "n_sources": len(sources_map),
        "n_query_entities": len(query_entities),
        "matched_entity_ratio": ratio,
    }


def has_temporal_question(question: str) -> bool:
    q = f" {question.lower()} "
    markers = (
        " before ", " after ", " earlier ", " later ", " how many days ",
        " how long ", " how many weeks ", " more than ", " less than ",
        " between ", " chronological", " first ", " last ", " when ",
    )
    return any(m in q for m in markers)


def cap_context_for_slm(ctx: str, max_chars: int = 24000) -> str:
    """Keep top-ranked Entities and Sources within SLM's 32k context window."""
    if not ctx or len(ctx) <= max_chars:
        return ctx or ""
    if "-----Sources-----" in ctx:
        head, sources = ctx.split("-----Sources-----", 1)
        head_budget = min(len(head), max_chars // 3)
        src_budget = max_chars - head_budget - 32
        return head[:head_budget] + "\n-----Sources-----" + sources[:src_budget]
    return ctx[:max_chars]


def setup_rag_for_index(index_kind: str):
    if index_kind == "small":
        os.environ["EMBEDDING_PROFILE"] = "minilm"
        index_dir = SMALL_INDEX
    else:
        os.environ["EMBEDDING_PROFILE"] = "bge_m3"
        index_dir = LIHUA_INDEX

    torch.set_num_threads(4)
    with patch("minirag.minirag.set_logger"):
        rag = create_rag(str(index_dir))

    orig_embed = rag.embedding_func.func
    emb_cache = {}

    async def cached_embed(texts):
        missing = [t for t in texts if t not in emb_cache]
        if missing:
            vecs = await orig_embed(missing)
            for t, v in zip(missing, vecs):
                emb_cache[t] = v
        return np.stack([emb_cache[t] for t in texts])

    for store in (rag.entity_name_vdb, rag.relationships_vdb, rag.chunks_vdb):
        store.embedding_func = cached_embed

    graph = rag.chunk_entity_relation_graph
    orig_hops = graph.get_neighbors_within_k_hops
    hop_cache = {}

    async def cached_hops(entity, hops):
        key = (entity, hops)
        if key not in hop_cache:
            hop_cache[key] = await orig_hops(entity, hops)
        return hop_cache[key]

    graph.get_neighbors_within_k_hops = cached_hops
    return rag, index_dir


async def run_one_graphgate(
    rag,
    qid: str,
    question: str,
    base_url: str,
    model: str,
    api_key: str,
    *,
    root_top_k: int = 60,
    sub_top_k: int = 20,
    interval: float = 0.0,
):
    t_start = time.monotonic()
    retrieval_calls = 1
    llm_calls = 0

    # Module 1: De-hubbed Submodular Edge Coverage Retrieval
    root_ret = await qwen_retrieve(
        rag, question, base_url, model, api_key, top_k=root_top_k, submodular=True, interval=interval
    )
    llm_calls += 1
    root_ctx = cap_context_for_slm(root_ret["context"])
    graph_meta = extract_graph_meta(root_ctx, root_ret["entities_from_query"])

    # Module 3a: Root Leaf Event-Witness Extraction (no logprobs dependency!)
    root_leaf = await call_qwen_chat_async(
        base_url,
        model,
        api_key,
        GRAPHGATE_LEAF_SYSTEM,
        f"Query:\n{question}\n\nRetrieved Graph & Sources:\n{root_ctx}",
        max_tokens=1536,
        request_logprobs=False,
    )
    llm_calls += 1
    root_leaf_obj = extract_json_block(root_leaf["content"])
    if interval > 0:
        await asyncio.sleep(interval)

    verified_root_cards, dropped_root_cards = verify_and_filter_cards(root_leaf_obj, root_ctx)
    if isinstance(root_leaf_obj, dict):
        root_leaf_obj["evidence_cards"] = verified_root_cards
        root_leaf_obj["dropped_ungrounded_cards"] = dropped_root_cards

    ev_status = str(root_leaf_obj.get("evidence_status") or "").strip().lower() if isinstance(root_leaf_obj, dict) else "absent"
    root_missing = is_missing(root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else "parse_error")
    multi_q = needs_multi_evidence(question)
    n_verified = len(verified_root_cards)
    n_distinct = count_distinct_verified_units(verified_root_cards)
    cov_ok = (n_distinct >= 2) if multi_q else (n_verified >= 1)

    # -----------------------------------------------------------------------
    # Module 2: 3-Way Graph-Evidence Gate (ACCEPT / ABSTAIN-PRUNE / GAP-EXPAND)
    # -----------------------------------------------------------------------

    # GATE 1: ACCEPT (Direct Fast Path)
    if ev_status == "sufficient" and not root_missing and cov_ok:
        early_payload = [{"branch_id": "B0_root", "sub_query": question, "leaf_result": root_leaf_obj}]
        tfacts = compute_temporal_facts(early_payload)
        # Only call root aggregator on fast path if symbolic temporal arithmetic is needed
        if tfacts and has_temporal_question(question):
            user_msg = (
                f"Original Question:\n{question}\n\n"
                f"Verified Evidence Cards:\n{json.dumps(early_payload, ensure_ascii=False, indent=2)}\n\n"
                f"Verified Symbolic Temporal Arithmetic:\n{json.dumps(tfacts, ensure_ascii=False, indent=2)}"
            )
            agg_res = await call_qwen_chat_async(
                base_url, model, api_key, UNIFIED_ROOT_BACKTRACE_SYSTEM, user_msg, max_tokens=512
            )
            llm_calls += 1
            final_answer = agg_res["content"]
            gate_action = "ACCEPT_TEMPORAL"
        else:
            final_answer = str(root_leaf_obj.get("leaf_answer") or "").strip()
            if not final_answer:
                final_answer = "Based on the retrieved records: " + "; ".join(
                    c.get("witness", "") for c in verified_root_cards[:3]
                )
            gate_action = "ACCEPT_DIRECT"

        return {
            "query_id": qid,
            "method": "graphgate_v4",
            "question": question,
            "early_pruned": True,
            "gate_action": gate_action,
            "graph_meta": graph_meta,
            "retrieval_calls": retrieval_calls,
            "llm_calls": llm_calls,
            "root_entities": root_ret["entities_from_query"],
            "root_fast_path": {
                "evidence_status": ev_status,
                "root_missing": root_missing,
                "verified_cards": n_verified,
                "dropped_cards": dropped_root_cards,
                "distinct_units": n_distinct,
                "root_leaf_result": root_leaf_obj,
            },
            "decomposition": None,
            "branches": [],
            "answer": final_answer,
            "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
        }

    # GATE 2: ABSTAIN-PRUNE (Negative Early Pruning for Unanswerable / Null Queries)
    # High-precision rule: 0 verified witness cards AND model reports absent (or 0 sources retrieved)
    # AND no genuinely unseen bridge entity to try for a multi-hop query.
    fb_ents_raw = root_leaf_obj.get("fallback_entities") if isinstance(root_leaf_obj, dict) else []
    root_ents_lower = {e.lower() for e in root_ret["entities_from_query"]}
    new_fb_ents = [
        str(e).strip()
        for e in (fb_ents_raw if isinstance(fb_ents_raw, list) else [])
        if str(e).strip() and str(e).strip().lower() not in root_ents_lower
    ]

    if n_verified == 0 and (graph_meta["n_sources"] == 0 or (ev_status == "absent" and not multi_q and not new_fb_ents)):
        abstain_ans = str(root_leaf_obj.get("leaf_answer") or "").strip() if isinstance(root_leaf_obj, dict) else ""
        if not abstain_ans or len(abstain_ans) < 10:
            missing_txt = root_leaf_obj.get("missing_info") if isinstance(root_leaf_obj, dict) else None
            abstain_ans = (
                f"There is insufficient information in the provided records to answer this question"
                f"{': ' + str(missing_txt) if is_missing(missing_txt) else '.'}"
            )
        return {
            "query_id": qid,
            "method": "graphgate_v4",
            "question": question,
            "early_pruned": True,
            "gate_action": "ABSTAIN_PRUNE",
            "graph_meta": graph_meta,
            "retrieval_calls": retrieval_calls,
            "llm_calls": llm_calls,
            "root_entities": root_ret["entities_from_query"],
            "root_fast_path": {
                "evidence_status": ev_status,
                "root_missing": root_missing,
                "verified_cards": n_verified,
                "dropped_cards": dropped_root_cards,
                "distinct_units": n_distinct,
                "root_leaf_result": root_leaf_obj,
            },
            "decomposition": None,
            "branches": [],
            "answer": abstain_ans,
            "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
        }

    # GATE 3: GAP-TARGETED EXPAND
    branches = []
    dec_obj = None
    gap_query = str(root_leaf_obj.get("gap_query") or "").strip() if isinstance(root_leaf_obj, dict) else ""
    if gap_query.lower() in ("null", "none", "n/a", ""):
        gap_query = ""

    # 3a. 1-Way Gap-Targeted Expansion when side 1 is already grounded (or single-hop partial)
    if gap_query and (n_verified >= 1 or (ev_status == "partial" and not multi_q)):
        gate_action = "GAP_EXPAND_1WAY"
        ret = await qwen_retrieve(
            rag, gap_query, base_url, model, api_key, top_k=sub_top_k, submodular=True, interval=interval
        )
        retrieval_calls += 1
        llm_calls += 1
        leaf_res = await call_qwen_chat_async(
            base_url,
            model,
            api_key,
            GRAPHGATE_LEAF_SYSTEM,
            f"Sub-query:\n{gap_query}\n\nRetrieved Graph & Sources:\n{cap_context_for_slm(ret['context'], 18000)}",
            max_tokens=1536,
        )
        llm_calls += 1
        leaf_obj = extract_json_block(leaf_res["content"])
        v_cards, d_cards = verify_and_filter_cards(leaf_obj, ret["context"])
        if isinstance(leaf_obj, dict):
            leaf_obj["evidence_cards"] = v_cards
            leaf_obj["dropped_ungrounded_cards"] = d_cards
        branches.append(
            {
                "branch_id": "B1_gap",
                "sub_query": gap_query,
                "entities_from_query": ret["entities_from_query"],
                "verified_cards": len(v_cards),
                "leaf_result": leaf_obj,
                "entity_fallback_used": False,
            }
        )
    else:
        # 3b. Adaptive 2-Way Decomposition (for uncovered multi-hop) or 1-Way Unseen Entity Fallback
        if multi_q:
            gate_action = "GAP_EXPAND_2WAY"
            dec_res = await call_qwen_chat_async(
                base_url,
                model,
                api_key,
                UNIFIED_DECOMPOSE_SYSTEM,
                f"Question:\n{question}\n\nInitial Missing Info:\n{root_leaf_obj.get('missing_info') if isinstance(root_leaf_obj, dict) else 'missing evidence'}",
                max_tokens=512,
            )
            llm_calls += 1
            dec_obj = extract_json_block(dec_res["content"])
            sub_queries = dec_obj.get("sub_queries") if isinstance(dec_obj, dict) else None
            if isinstance(dec_obj, dict) and dec_obj.get("decomposable") and isinstance(sub_queries, list) and len(sub_queries) >= 2:
                for idx, sq in enumerate(sub_queries[:2], start=1):
                    sq = str(sq).strip()
                    ret = await qwen_retrieve(
                        rag, sq, base_url, model, api_key, top_k=sub_top_k, submodular=True, interval=interval
                    )
                    retrieval_calls += 1
                    llm_calls += 1
                    leaf_res = await call_qwen_chat_async(
                        base_url,
                        model,
                        api_key,
                        GRAPHGATE_LEAF_SYSTEM,
                        f"Sub-query:\n{sq}\n\nRetrieved Graph & Sources:\n{cap_context_for_slm(ret['context'], 18000)}",
                        max_tokens=1536,
                    )
                    llm_calls += 1
                    leaf_obj = extract_json_block(leaf_res["content"])
                    v_cards, d_cards = verify_and_filter_cards(leaf_obj, ret["context"])
                    if isinstance(leaf_obj, dict):
                        leaf_obj["evidence_cards"] = v_cards
                        leaf_obj["dropped_ungrounded_cards"] = d_cards
                    branches.append(
                        {
                            "branch_id": f"B{idx}",
                            "sub_query": sq,
                            "entities_from_query": ret["entities_from_query"],
                            "verified_cards": len(v_cards),
                            "leaf_result": leaf_obj,
                            "entity_fallback_used": False,
                        }
                    )
        else:
            gate_action = "GAP_EXPAND_ENTITY"

        if not branches and new_fb_ents:
            fb_ret = await qwen_retrieve(
                rag,
                question,
                base_url,
                model,
                api_key,
                top_k=sub_top_k,
                submodular=True,
                override_entities=new_fb_ents[:3],
                interval=interval,
            )
            retrieval_calls += 1
            fb_leaf = await call_qwen_chat_async(
                base_url,
                model,
                api_key,
                GRAPHGATE_LEAF_SYSTEM,
                f"Query:\n{question}\n\nEntity-Focused Graph & Sources:\n{cap_context_for_slm(fb_ret['context'], 18000)}",
                max_tokens=1536,
            )
            llm_calls += 1
            fb_obj = extract_json_block(fb_leaf["content"])
            v_cards, d_cards = verify_and_filter_cards(fb_obj, fb_ret["context"])
            if isinstance(fb_obj, dict):
                fb_obj["evidence_cards"] = v_cards
                fb_obj["dropped_ungrounded_cards"] = d_cards
            branches.append(
                {
                    "branch_id": "B_ENT",
                    "sub_query": question,
                    "entities_from_query": new_fb_ents[:3],
                    "verified_cards": len(v_cards),
                    "leaf_result": fb_obj,
                    "entity_fallback_used": True,
                }
            )

    # Post-expansion Zero-Witness Guard: if still 0 verified cards across B0_root + all branches, abstain faithfully
    total_verified = n_verified + sum(b.get("verified_cards", 0) for b in branches)
    if total_verified == 0:
        abstain_ans = (
            "There is insufficient information in the provided records to answer this question."
        )
        return {
            "query_id": qid,
            "method": "graphgate_v4",
            "question": question,
            "early_pruned": False,
            "gate_action": "ABSTAIN_POST_EXPAND",
            "graph_meta": graph_meta,
            "retrieval_calls": retrieval_calls,
            "llm_calls": llm_calls,
            "root_entities": root_ret["entities_from_query"],
            "root_fast_path": {
                "evidence_status": ev_status,
                "root_missing": root_missing,
                "verified_cards": n_verified,
                "dropped_cards": dropped_root_cards,
                "distinct_units": n_distinct,
                "root_leaf_result": root_leaf_obj,
            },
            "decomposition": dec_obj,
            "branches": branches,
            "answer": abstain_ans,
            "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
        }

    # Module 3b: Root-Preserving Backtracing + Symbolic Temporal Verifier
    payload = [{"branch_id": "B0_root", "sub_query": question, "leaf_result": root_leaf_obj}]
    for b in branches:
        payload.append(
            {
                "branch_id": b["branch_id"],
                "sub_query": b["sub_query"],
                "leaf_result": b["leaf_result"],
            }
        )

    tfacts = compute_temporal_facts(payload)
    user_msg = (
        f"Original Question:\n{question}\n\n"
        f"Verified Evidence Cards (B0_root + Gap Branches):\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )
    if tfacts:
        user_msg += f"\n\nVerified Symbolic Temporal Arithmetic:\n{json.dumps(tfacts, ensure_ascii=False, indent=2)}"

    agg_res = await call_qwen_chat_async(
        base_url, model, api_key, UNIFIED_ROOT_BACKTRACE_SYSTEM, user_msg, max_tokens=512
    )
    llm_calls += 1
    if interval > 0:
        await asyncio.sleep(interval)

    return {
        "query_id": qid,
        "method": "graphgate_v4",
        "question": question,
        "early_pruned": False,
        "gate_action": gate_action,
        "graph_meta": graph_meta,
        "retrieval_calls": retrieval_calls,
        "llm_calls": llm_calls,
        "root_entities": root_ret["entities_from_query"],
        "root_fast_path": {
            "evidence_status": ev_status,
            "root_missing": root_missing,
            "verified_cards": n_verified,
            "dropped_cards": dropped_root_cards,
            "distinct_units": n_distinct,
            "root_leaf_result": root_leaf_obj,
        },
        "decomposition": dec_obj,
        "branches": branches,
        "answer": agg_res["content"],
        "total_latency_ms": round((time.monotonic() - t_start) * 1000, 1),
    }


def export_csv(out_dir: Path, qids: list[str], qset: dict, csv_path: Path):
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Question", "Gold Answer", "minirag"])
        for qid in qids:
            rec = read_json(out_dir / f"Q{qid}.json")
            ans = (rec.get("answer") or "").replace("\n", " ").replace("\r", " ").strip()
            w.writerow([qset[qid]["question"], qset[qid]["answer"], ans])
    print(f"Exported {csv_path} ({len(qids)} rows)", flush=True)


async def main():
    ap = argparse.ArgumentParser(description="GraphGate-RAG v4 Main Method")
    ap.add_argument("--index", choices=("large", "small"), default="large")
    ap.add_argument("--out-subdir", default="graphgate_v4_large")
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--interval", type=float, default=0.0)
    ap.add_argument("--qids", default="", help="Comma-separated qids; empty = all 637")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    base_url, model, api_key = load_qwen_config()
    qset = read_json(LIHUA_QSET)
    if args.qids.strip():
        qids = [x.strip() for x in args.qids.split(",") if x.strip()]
    else:
        qids = sorted(qset.keys(), key=int)
    if args.limit > 0:
        qids = qids[: args.limit]

    rag, index_dir = setup_rag_for_index(args.index)
    out_dir = EXP_DIR / args.out_subdir
    out_dir.mkdir(parents=True, exist_ok=True)

    sem = asyncio.Semaphore(max(1, args.concurrency))
    pending = []
    done = 0
    for idx, qid in enumerate(qids, 1):
        qfile = out_dir / f"Q{qid}.json"
        if qfile.exists():
            done += 1
        else:
            pending.append((idx, qid, qfile))

    print(
        f"[GraphGate-v4] index={index_dir.name} | model={model} | total={len(qids)} "
        f"| done={done} | pending={len(pending)} | concurrency={args.concurrency}",
        flush=True,
    )

    async def _worker(idx, qid, qfile):
        nonlocal done
        qitem = qset[qid]
        async with sem:
            print(f"[GG-v4 START {idx}/{len(qids)}] Q{qid} ({qitem['type']}): {qitem['question'][:80]}", flush=True)
            rec = await run_one_graphgate(
                rag, qid, qitem["question"], base_url, model, api_key, interval=args.interval
            )
            rec["reference_answer"] = qitem["answer"]
            rec["type"] = qitem["type"]
            rec["index"] = index_dir.name
            write_json(qfile, rec)
            done += 1
            print(
                f"[GG-v4 DONE {done}/{len(qids)}] Q{qid} ({qitem['type']}) | action={rec['gate_action']} "
                f"| RN={rec['retrieval_calls']} | LLM={rec['llm_calls']} | lat={rec['total_latency_ms']}ms",
                flush=True,
            )

    orig_edge_vote = operate.edge_vote_path
    operate.edge_vote_path = indexed_edge_vote
    try:
        if pending:
            await asyncio.gather(*(_worker(idx, qid, qfile) for idx, qid, qfile in pending))
    finally:
        operate.edge_vote_path = orig_edge_vote

    records = [read_json(out_dir / f"Q{qid}.json") for qid in qids]
    n = len(records)
    action_counts = {}
    for r in records:
        a = r.get("gate_action", "unknown")
        action_counts[a] = action_counts.get(a, 0) + 1
    stats = {
        "method": "graphgate_v4",
        "index": index_dir.name,
        "n": n,
        "action_counts": action_counts,
        "early_pruned_rate": round(sum(1 for r in records if r.get("early_pruned")) / n, 4) if n else 0.0,
        "avg_retrieval_calls": round(sum(r.get("retrieval_calls", 0) for r in records) / n, 2) if n else 0.0,
        "avg_llm_calls": round(sum(r.get("llm_calls", 0) for r in records) / n, 2) if n else 0.0,
        "avg_latency_ms": round(sum(r.get("total_latency_ms", 0) for r in records) / n, 1) if n else 0.0,
    }
    write_json(out_dir / "run_summary.json", stats)
    export_csv(out_dir, qids, qset, EXP_DIR / f"{args.out_subdir}.csv")
    print("\n=== GRAPHGATE-RAG V4 STATS ===", flush=True)
    print(json.dumps(stats, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
