"""Paired 3-arm retrieval verification on LiHua-World (637 queries) using existing index."""
import argparse
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))

import numpy as np
import torch
from minirag import QueryParam, operate, utils
from minirag.utils import encode_string_by_tiktoken

ARMS = {
    "original": {},
    "accumulate": {"mini_accumulate_path_sources": True},
    "submodular": {"mini_submodular_edge_coverage": True},
}


def load_lihua_queries():
    qset = json.loads((ROOT / "dataset/LiHua-World/qa/query_set.json").read_text(encoding="utf-8"))
    pdir = ROOT / "experiments/full_lihua_acc_20261021/runs/full637_v2/parsing"
    queries = []
    for qid_str in sorted(qset.keys(), key=int):
        q = qset[qid_str]
        pfile = pdir / f"{qid_str}.json"
        pdata = json.loads(pfile.read_text(encoding="utf-8"))
        ev_str = q.get("evidence", "") or ""
        ev_stamps = re.findall(r"\d{8}_\d{2}:\d{2}", ev_str)
        queries.append({
            "qid": qid_str,
            "question": q["question"],
            "type": q.get("type", "Unknown"),
            "evidence": ev_stamps,
            "parsed_json": json.dumps({
                "entities_from_query": pdata.get("entities_from_query", []),
                "answer_type_keywords": pdata.get("answer_type_keywords", []),
            }, ensure_ascii=False),
        })
    return queries


def parse_minirag_log_entities(log_path):
    """Extract the exact Qwen-parsed entities_from_query from minirag.log for all 637 queries."""
    lines = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()
    per_query = []
    cur_ents = []
    pat = re.compile(r"Query: (.*), top_k: (\d+), cosine_better_than_threshold:")
    for line in lines:
        m = pat.search(line)
        if not m:
            continue
        qtext, topk = m.group(1), int(m.group(2))
        if topk == 60:
            cur_ents.append(qtext)
        elif topk == 30:
            per_query.append((qtext, cur_ents))
            cur_ents = []
    return per_query


async def evaluate_index(index_dir: Path, embedding_profile: str, use_qwen_log_ents: bool, save_contexts_dir: Path | None = None):
    os.environ["EMBEDDING_PROFILE"] = embedding_profile
    os.environ["LLM_PROFILE"] = "qwen" if embedding_profile == "minilm" else "default"
    torch.set_num_threads(4)
    from model_config import create_rag

    queries = load_lihua_queries()
    if use_qwen_log_ents and (index_dir / "minirag.log").exists():
        logged = parse_minirag_log_entities(index_dir / "minirag.log")
        if len(logged) == len(queries):
            for q, (qtext, ents) in zip(queries, logged):
                if qtext.strip() == q["question"].strip() and ents:
                    pdata = json.loads(q["parsed_json"])
                    pdata["entities_from_query"] = ents
                    q["parsed_json"] = json.dumps(pdata, ensure_ascii=False)
            print(f"Loaded exact Qwen-extracted entities from {index_dir / 'minirag.log'} for {len(logged)} queries", flush=True)

    with patch("minirag.minirag.set_logger"):
        rag = create_rag(str(index_dir))

    # Cache embeddings in memory across all 3 arms so each text is embedded only once!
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
    orig_k_hops = graph.get_neighbors_within_k_hops
    hop_cache = {}

    async def cached_hops(entity, hops):
        key = (entity, hops)
        if key not in hop_cache:
            hop_cache[key] = await orig_k_hops(entity, hops)
        return hop_cache[key]

    graph.get_neighbors_within_k_hops = cached_hops

    # Fast indexed edge vote (identical to native edge_vote_path)
    from collections import defaultdict
    from copy import deepcopy

    def indexed_edge_vote(paths, edges):
        votes_by_edge = defaultdict(list)
        for rank, edge in enumerate(edges):
            pair = edge["src_id"], edge["tgt_id"]
            votes_by_edge[pair].append((rank, pair))
        result = deepcopy(paths)
        relations_by_path = {}
        for anchor in result.values():
            for path, scores in anchor["Path"].items():
                if not scores:
                    continue
                hops = set(zip(path, path[1:]))
                votes = sorted(vote for hop in hops for vote in votes_by_edge.get(hop, ()))
                if votes:
                    relations_by_path.setdefault(path, []).extend(pair for _, pair in votes)
                scores.append(len(votes))
        return result, relations_by_path

    # Pre-cache vector queries per (store_id, text, top_k) across all 3 arms!
    class CachedVDB:
        def __init__(self, store):
            self.store = store
            self.cache = {}

        async def query(self, text, top_k):
            key = (text, top_k)
            if key not in self.cache:
                self.cache[key] = await self.store.query(text, top_k=top_k)
            return self.cache[key]

    results_by_arm = {arm: [] for arm in ARMS}
    totals = {arm: Counter() for arm in ARMS}
    by_type = {arm: defaultdict(Counter) for arm in ARMS}

    for idx, q in enumerate(queries):
        v_ent = CachedVDB(rag.entity_name_vdb)
        v_rel = CachedVDB(rag.relationships_vdb)
        v_chk = CachedVDB(rag.chunks_vdb)

        async def fake_llm(prompt, **kwargs):
            return q["parsed_json"]

        ev = q["evidence"]
        qtype = q["type"]
        ctx_pair = {}

        for arm, flags in ARMS.items():
            with patch.multiple(operate, edge_vote_path=indexed_edge_vote):
                ctx = await operate.minirag_query(
                    q["question"],
                    graph,
                    rag.entities_vdb,
                    v_ent,
                    v_rel,
                    v_chk,
                    rag.text_chunks,
                    cached_embed,
                    QueryParam(mode="mini", only_need_context=True, **flags),
                    {"llm_model_func": fake_llm},
                )
            ctx_pair[arm] = ctx
            src_part = ctx.split("-----Sources-----", 1)[1] if ctx and "-----Sources-----" in ctx else ""
            hits = sum(1 for ts in ev if ts in src_part)
            comp = bool(ev) and (hits == len(ev))
            toks = len(encode_string_by_tiktoken(src_part)) if src_part else 0
            results_by_arm[arm].append({"qid": q["qid"], "type": qtype, "hits": hits, "total": len(ev), "complete": comp, "tokens": toks})
            totals[arm]["facts"] += hits
            totals[arm]["total_facts"] += len(ev)
            totals[arm]["complete"] += int(comp)
            totals[arm]["answerable"] += int(bool(ev))
            totals[arm]["tokens"] += toks
            totals[arm]["no_context"] += int(ctx is None)
            by_type[arm][qtype]["facts"] += hits
            by_type[arm][qtype]["total_facts"] += len(ev)
            by_type[arm][qtype]["complete"] += int(comp)
            by_type[arm][qtype]["count"] += 1

        if save_contexts_dir is not None:
            save_contexts_dir.mkdir(parents=True, exist_ok=True)
            (save_contexts_dir / f"{q['qid']}.json").write_text(
                json.dumps({
                    "qid": q["qid"],
                    "question": q["question"],
                    "type": qtype,
                    "evidence": ev,
                    "original": ctx_pair["original"],
                    "accumulate": ctx_pair["accumulate"],
                    "submodular": ctx_pair["submodular"],
                }, ensure_ascii=False),
                encoding="utf-8",
            )

        if (idx + 1) % 100 == 0 or idx + 1 == len(queries):
            print(f"Processed {idx + 1}/{len(queries)} queries...", flush=True)

    print("\n=== LIHUA-WORLD SUMMARY (" + index_dir.name + ") ===", flush=True)
    for arm in ARMS:
        t = totals[arm]
        print(
            f"{arm:12s} | facts={t['facts']:3d}/{t['total_facts']} ({t['facts']/t['total_facts']:.2%}) "
            f"| complete={t['complete']:3d}/{t['answerable']} ({t['complete']/t['answerable']:.2%}) "
            f"| tokens={t['tokens']:,d} | no_ctx={t['no_context']}"
        )
        for qt in ("Single", "Multi"):
            bt = by_type[arm][qt]
            print(
                f"   [{qt:6s}] facts={bt['facts']:3d}/{bt['total_facts']} ({bt['facts']/bt['total_facts']:.2%}) "
                f"| complete={bt['complete']:3d}/{bt['count']} ({bt['complete']/bt['count']:.2%})"
            )

    # Paired win/loss vs original and vs accumulate
    for ref in ("original", "accumulate"):
        fg = fl = qg = ql = cg = cl = 0
        for r, s in zip(results_by_arm[ref], results_by_arm["submodular"]):
            diff = s["hits"] - r["hits"]
            if diff > 0:
                fg += diff; qg += 1
            elif diff < 0:
                fl += -diff; ql += 1
            if s["complete"] and not r["complete"]:
                cg += 1
            elif r["complete"] and not s["complete"]:
                cl += 1
        print(f"submodular vs {ref:10s} | facts +{fg}/-{fl} (net {fg-fl:+d}) | queries +{qg}/-{ql} | complete +{cg}/-{cl} (net {cg-cl:+d})")

    out_path = ROOT / "experiments" / f"lihua_submodular_{index_dir.name}.json"
    out_path.write_text(json.dumps({"index": index_dir.name, "totals": {k: dict(v) for k, v in totals.items()}, "by_type": {k: {t: dict(v) for t, v in d.items()} for k, d in by_type.items()}}, indent=2), encoding="utf-8")
    print("Saved report to", out_path, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", type=Path, default=ROOT / "LiHua-World-qwen3b-minilm")
    parser.add_argument("--embedding-profile", default="minilm")
    parser.add_argument("--use-qwen-log-ents", action="store_true")
    parser.add_argument("--save-contexts-dir", type=Path, default=None)
    args = parser.parse_args()
    asyncio.run(evaluate_index(args.index, args.embedding_profile, args.use_qwen_log_ents, args.save_contexts_dir))
