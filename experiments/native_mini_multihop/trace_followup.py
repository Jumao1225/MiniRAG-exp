"""Replay native retrieval and attribute missing development evidence."""
import argparse
import asyncio
from collections import Counter, defaultdict
from copy import deepcopy
from functools import lru_cache
import json
from unittest.mock import patch

import numpy as np
import paired
from minirag import utils

BASE = paired.RUN
RUN = BASE / "trace_followup"
INDEX = BASE / "index"


def cached_parse(prompt):
    settings = paired.read(BASE / "protocol.json")["model"]
    key = paired.digest([settings, prompt, None, [], {}])
    return paired.read(BASE / "responses" / f"{key}.json")["response"]


def embedding_file(text):
    return RUN / "embeddings" / f"{paired.digest(text)}.npy"


async def prepare_embeddings(queries):
    import networkx as nx
    from reproduce.model_config import local_embed

    graph = nx.read_graphml(INDEX / "graph_chunk_entity_relation.graphml")
    types = set()
    for _, node in graph.nodes(data=True):
        if "entity_type" in node:
            types.add(node["entity_type"].lower())
    del graph
    texts = set()
    for query in queries:
        question = query["question"]
        prompt = paired.PROMPTS["minirag_query2kwd"].format(query=question, TYPE_POOL=list(types))
        parsed = paired.loads(cached_parse(prompt))
        texts.update(parsed.get("entities_from_query", [])[:5])
        texts.add(question)
    pending = sorted((s for s in texts if not embedding_file(s).exists()), key=lambda s: (len(s), s))
    (RUN / "embeddings").mkdir(parents=True, exist_ok=True)
    for start in range(0, len(pending), 16):
        batch = pending[start:start + 16]
        vectors = await local_embed(batch)
        for content, vector in zip(batch, vectors, strict=True):
            np.save(embedding_file(content), vector)
        print(f"Embedded {start + len(batch)}/{len(pending)}", flush=True)


def loss_cases():
    report = paired.read(BASE / "sources.json")["per_query"]
    return {
        qid: sorted(set(arms["accumulate"]["voted_edges"]) - set(arms["accumulate"]["sources"]))
        for qid, arms in report.items()
        if set(arms["accumulate"]["voted_edges"]) - set(arms["accumulate"]["sources"])
    }


def indexed_edge_vote(paths, edges):
    """Equivalent native votes in original vector order, indexed by directed hop."""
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


@lru_cache(maxsize=2)
def token_masks(tokens):
    masks = {}
    for position, token in enumerate(tokens):
        masks[token] = masks.get(token, 0) | (1 << position)
    return masks


def token_edit_distance(target, sentence):
    """Unit-cost Levenshtein distance via Myers' bit-vector recurrence."""
    if not target:
        return len(sentence)
    masks = token_masks(tuple(target))
    high_bit = 1 << (len(target) - 1)
    positive, negative = ~0, 0
    distance = len(target)
    for token in sentence:
        matches = masks.get(token, 0)
        vertical = matches | negative
        horizontal = (((matches & positive) + positive) ^ positive) | matches
        positive_shift = negative | ~(horizontal | positive)
        negative_shift = positive & horizontal
        distance += bool(positive_shift & high_bit) - bool(negative_shift & high_bit)
        positive_shift = (positive_shift << 1) | 1
        negative_shift <<= 1
        positive = negative_shift | ~(vertical | positive_shift)
        negative = positive_shift & vertical
    return distance


async def observe(rag, queries, *, replace=False):
    native_path = paired.operate.path2chunk
    native_rank = paired.operate.kwd2chunk
    model = paired.ModelCache()
    protocol = paired.read(BASE / "protocol.json")
    assert model.settings == protocol["model"]
    assert paired.embedding_settings() == protocol["embedding"]
    assert paired.seal_index(INDEX) == protocol["index"]
    seals = paired.read(BASE / "retrieval_seal.json")
    stores = (rag.entity_name_vdb, rag.relationships_vdb, rag.chunks_vdb)
    embed = stores[0].embedding_func
    embeddings = {}

    async def cached_embed(texts):
        key = tuple(texts)
        if key not in embeddings:
            if all(embedding_file(t).exists() for t in texts):
                embeddings[key] = np.stack([np.load(embedding_file(t)) for t in texts])
            else:
                embeddings[key] = await embed(texts)
        return embeddings[key]

    for store in stores:
        store.embedding_func = cached_embed

    graph = rag.chunk_entity_relation_graph
    get_paths = graph.get_neighbors_within_k_hops
    cached_paths = {}

    async def paths(entity, hops):
        key = (entity, hops)
        if key not in cached_paths:
            cached_paths[key] = await get_paths(entity, hops)
        return cached_paths[key]

    graph.get_neighbors_within_k_hops = paths
    experiment = RUN / "path_replacement"
    raw_run = experiment / "native" if replace else RUN
    arm = "intervention" if replace else "accumulate"
    flags = (paired.FLAGS[0], "mini_replace_redundant_path_source") if replace else (paired.FLAGS[0],)
    if replace:
        from replay_ranking import SOURCE_MARKER, render_sources
        chunks = paired.read(INDEX / "kv_store_text_chunks.json")
        paired.freeze(experiment / "protocol.json", {
            "index": protocol["index"], "queries": protocol["questions"],
            "baseline_retrieval_seal": paired.sha(BASE / "retrieval_seal.json"),
            "control_flags": [paired.FLAGS[0]], "intervention_flags": list(flags),
            "score_loss_limit": 0.20, "path": "highest score among paths with at least two distinct voted edges",
            "max_replacements_per_entity": 1, "shared_entities_context": "sealed accumulate arm",
            "code": {str(p.relative_to(paired.ROOT)): paired.sha(p) for p in (
                paired.ROOT / "minirag/operate.py", paired.ROOT / "minirag/base.py",
                paired.ROOT / "minirag/utils.py", BASE / "trace_followup.py", BASE / "replay_ranking.py",
            )},
        })
    for query in queries:
        qid = query["qid"]
        original_file = BASE / "retrieval" / f"{qid}.json"
        if paired.sha(original_file) != seals[qid]:
            raise ValueError(f"Baseline retrieval seal mismatch: {qid}")
        target = (experiment / "retrieval" if replace else RUN / "observations") / f"{qid}.json"
        if target.exists():
            continue
        replay_file = raw_run / "retrieval" / f"{qid}.json"
        replay_file.unlink(missing_ok=True)
        anchors = {}
        ranking = {}
        original_by_selection = {}
        replacements = []

        def record(entity, scores, selected, paths, replacement):
            if replace:
                original_by_selection[id(selected)] = [cid for cid, _ in scores[:3]]
                if replacement is not None:
                    replacements.append({"entity": entity, **replacement})
            else:
                anchors[entity] = dict(scores=scores, selected=selected, paths=paths)

        async def observed_path(*args, **kwargs):
            return await native_path(*args, **kwargs, observer=record)

        def observed_rank(entities, chunks_ids, chunk_nums, **kwargs):
            if replace:
                baseline_inputs = {
                    key: [{**row, "Path": original_by_selection[id(row["Path"])]} for row in rows]
                    for key, rows in entities.items()
                }
                ranking["control"] = native_rank(baseline_inputs, chunks_ids, chunk_nums, **kwargs)
            else:
                ranking.update(
                    entities={key: [{**row, "Score": float(row["Score"])} for row in rows]
                              for key, rows in entities.items()},
                    chunks_ids=chunks_ids, chunk_nums=chunk_nums,
                )
            return native_rank(entities, chunks_ids, chunk_nums, **kwargs)

        async def parse(prompt):
            return cached_parse(prompt)

        answer_counts = None

        def count_answers(path, answers):
            nonlocal answer_counts
            if answer_counts is None:
                answer_counts = Counter(answers)
            return sum(min(count, answer_counts[entity]) for entity, count in Counter(path).items())

        with patch.multiple(paired, RUN=raw_run, ARMS={arm: flags}), \
                patch.multiple(paired.operate, path2chunk=observed_path, kwd2chunk=observed_rank,
                               edge_vote_path=indexed_edge_vote), \
                patch.multiple(utils, count_elements_in_tuple=count_answers, edit_distance=token_edit_distance):
            # Pass the same native index handle through the per-query runner.
            with patch.object(paired, "create_rag", lambda _: rag):
                await paired.retrieve(INDEX, [query], parse)
        replay = paired.read(replay_file)[arm]
        original = paired.read(original_file)["accumulate"]
        if "error" in replay:
            raise ValueError(f"Replay error on {qid}: {replay}")
        if replace:
            control_ids = ranking.get("control", [])
            control_context, control_sources = render_sources(original["context"], control_ids, chunks)
            if (control_context != original["context"]
                    or sorted(control_ids) != original["stages"]["ranked_chunks"]
                    or control_sources != original["stages"]["sources"]
                    or {cid for ids in original_by_selection.values() for cid in ids}
                    != set(original["stages"]["anchor_chunks"])
                    or any(replay["stages"][stage] != original["stages"][stage]
                           for stage in ("voted_edges", "path_sources_read"))):
                raise ValueError(f"Same-pool control differs from sealed baseline: {qid}")
            if (replay["context"] is None) != (original["context"] is None):
                raise ValueError(f"Native context availability changed unexpectedly: {qid}")
            if original["context"] is not None:
                prefix = original["context"].split(SOURCE_MARKER, 1)[0]
                replay["context"] = prefix + SOURCE_MARKER + replay["context"].split(SOURCE_MARKER, 1)[1]
            replay["replacements"] = replacements
            paired.write(target, {"original": original, "intervention": replay})
            print(f"Verified pair {qid}; replaced anchors={len(replacements)}", flush=True)
            continue
        differences = [key for key in original if replay.get(key) != original[key]]
        if differences:
            print(f"Replay differences on {qid}: {differences}", flush=True)
        paired.write(target, {"anchors": anchors, "ranking": ranking, "differences": differences})


def evidence_chunks():
    chunks = paired.read(INDEX / "kv_store_text_chunks.json")
    names = {
        paired.compute_mdhash_id(paired.clean_text(path.read_text(encoding="utf-8")), prefix="doc-"): path.stem
        for path in (paired.CORPUS / "data").glob("*.txt")
    }
    by_doc = {}
    for cid, chunk in chunks.items():
        by_doc.setdefault(names[chunk["full_doc_id"]], {})[cid] = paired.normalized_space(chunk["content"])
    return {
        q["qid"]: [
            {cid for cid, content in by_doc.get(fact["doc_id"], {}).items()
             if paired.normalized_space(fact["fact"]) in content}
            for fact in q["evidence"]
        ]
        for q in paired.verify_dev("dev_evaluation.json")
    }


def diagnose(losses):
    evidence = evidence_chunks()
    fact_counts = Counter()
    question_counts = Counter()
    verification = Counter()
    output = {}
    for qid, missing in losses.items():
        trace = paired.read(RUN / "observations" / f"{qid}.json")
        anchors = trace["anchors"]
        candidates = {cid for a in anchors.values() for cid, _ in a["scores"]}
        selected = {cid for a in anchors.values() for cid in a["selected"]}
        original = paired.read(BASE / "retrieval" / f"{qid}.json")["accumulate"]
        replay = paired.read(RUN / "retrieval" / f"{qid}.json")["accumulate"]
        stages = original["stages"]
        if stages != replay["stages"] or selected != set(stages["anchor_chunks"]):
            raise ValueError(f"Stage attribution requires matching replay stages: {qid}")
        verification.update(stages_identical=1, complete_context_identical=replay["context"] == original["context"],
                            sources_text_identical=replay["context"].split("-----Sources-----", 1)[1]
                            == original["context"].split("-----Sources-----", 1)[1])
        rows = []
        for fact in missing:
            ids = evidence[qid][fact]
            voted_ids = ids.intersection(stages["voted_edges"])
            stage = ("after_global_rank" if ids.intersection(stages["ranked_chunks"]) else
                     "global_rank" if ids & selected else "anchor_top3" if ids & candidates else
                     "absent_from_candidates")
            voted_stage = ("after_global_rank" if voted_ids.intersection(stages["ranked_chunks"]) else
                           "global_rank" if voted_ids & selected else "anchor_top3" if voted_ids & candidates else
                           "absent_from_candidates")
            swaps = []
            if stage == "anchor_top3":
                for entity, anchor in anchors.items():
                    scores = dict(anchor["scores"])
                    chosen = set(anchor["selected"])
                    multi_hop = [path for path in anchor["paths"] if len(path["relations"]) >= 2]
                    best_score = max((path["score"] for path in multi_hop), default=0)
                    for path in multi_hop:
                        relations = [(edge, set(sources)) for edge, sources in path["relations"]]
                        covered = [(edge, sources & chosen) for edge, sources in relations if sources & chosen]
                        for missing_edge, sources in relations:
                            if sources & chosen:
                                continue
                            for incoming in sorted(sources & scores.keys() & ids):
                                for outgoing in anchor["selected"]:
                                    repeated = [edge for edge, hits in covered if outgoing in hits and len(hits) > 1]
                                    if repeated and all(hits - {outgoing} for _, hits in covered):
                                        swaps.append(dict(entity=entity, path=path["path"], path_score=path["score"],
                                                          missing_edge=missing_edge, repeated_edges=repeated,
                                                          incoming=incoming, outgoing=outgoing,
                                                          scores=[scores[incoming], scores[outgoing]],
                                                          within_budget=(path["score"] == best_score
                                                                         and 5 * scores[incoming] >= 4 * scores[outgoing])))
            fact_counts[stage] += 1
            fact_counts[f"voted_blocks_{voted_stage}"] += 1
            fact_counts["redundant_top3"] += bool(swaps)
            fact_counts["redundant_within_budget"] += any(s["within_budget"] for s in swaps)
            rows.append(dict(fact=fact, stage=stage, voted_block_stage=voted_stage,
                             evidence_chunks=sorted(ids), voted_evidence_chunks=sorted(voted_ids), swaps=swaps))
        question_counts.update({row["stage"] for row in rows})
        question_counts["redundant_top3"] += any(row["swaps"] for row in rows)
        question_counts["redundant_within_budget"] += any(
            s["within_budget"] for row in rows for s in row["swaps"]
        )
        output[qid] = rows
    report = dict(questions=len(losses), facts=sum(map(len, losses.values())), verification=verification,
                  question_counts=question_counts, fact_counts=fact_counts, per_query=output)
    paired.write(RUN / "diagnosis.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "per_query"}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("embed", "observe", "diagnose", "replace"))
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    losses = loss_cases()
    assert len(losses) == 135
    if args.stage in ("embed", "observe", "replace"):
        import torch
        torch.set_num_threads(4)
        queries = paired.verify_dev("dev_queries.json")
        if not (args.all or args.stage == "replace"):
            queries = [q for q in queries if q["qid"] in losses]
        if args.stage == "embed":
            asyncio.run(prepare_embeddings(queries))
        else:
            with patch("minirag.minirag.set_logger"):
                rag = paired.create_rag(INDEX)
            asyncio.run(observe(rag, queries, replace=args.stage == "replace"))
    else:
        diagnose(losses)
