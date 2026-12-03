"""Run live 405-query paired retrieval for mini_submodular_edge_coverage."""
import asyncio
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch

import paired
from minirag import utils
from replay_ranking import SOURCE_MARKER
from trace_followup import (
    BASE,
    INDEX,
    RUN,
    cached_parse,
    embedding_file,
    indexed_edge_vote,
    token_edit_distance,
)

EXPERIMENT = RUN / "submodular_coverage"


async def run_all(queries):
    torch.set_num_threads(4)
    model = paired.ModelCache()
    protocol = paired.read(BASE / "protocol.json")
    assert model.settings == protocol["model"]
    assert paired.embedding_settings() == protocol["embedding"]
    assert paired.seal_index(INDEX) == protocol["index"]
    seals = paired.read(BASE / "retrieval_seal.json")

    with patch("minirag.minirag.set_logger"):
        rag = paired.create_rag(INDEX)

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

    paired.freeze(EXPERIMENT / "protocol.json", {
        "index": protocol["index"],
        "queries": protocol["questions"],
        "baseline_retrieval_seal": paired.sha(BASE / "retrieval_seal.json"),
        "control_flags": [paired.FLAGS[0]],
        "intervention_flags": ["mini_submodular_edge_coverage"],
        "method": "de-hubbed relation-edge valuation + submodular redundancy decay (alpha_vec=5.0, alpha_edge=2.0, gamma=0.5)",
        "shared_entities_context": "sealed accumulate arm",
        "code": {
            str(p.relative_to(paired.ROOT)): paired.sha(p)
            for p in (
                paired.ROOT / "minirag/operate.py",
                paired.ROOT / "minirag/base.py",
                paired.ROOT / "minirag/utils.py",
                BASE / "trace_followup.py",
                BASE / "replay_ranking.py",
                Path(__file__).resolve(),
            )
        },
    })

    raw_run = EXPERIMENT / "native"
    flags = ("mini_submodular_edge_coverage",)

    for idx, query in enumerate(queries):
        qid = query["qid"]
        original_file = BASE / "retrieval" / f"{qid}.json"
        if paired.sha(original_file) != seals[qid]:
            raise ValueError(f"Baseline retrieval seal mismatch: {qid}")
        target = EXPERIMENT / "retrieval" / f"{qid}.json"
        if target.exists():
            continue
        replay_file = raw_run / "retrieval" / f"{qid}.json"
        replay_file.unlink(missing_ok=True)

        async def parse(prompt):
            return cached_parse(prompt)

        answer_counts = None

        def count_answers(path, answers):
            nonlocal answer_counts
            if answer_counts is None:
                answer_counts = Counter(answers)
            return sum(min(count, answer_counts[entity]) for entity, count in Counter(path).items())

        with patch.multiple(paired, RUN=raw_run, ARMS={"intervention": flags}), \
                patch.multiple(paired.operate, edge_vote_path=indexed_edge_vote), \
                patch.multiple(utils, count_elements_in_tuple=count_answers, edit_distance=token_edit_distance), \
                patch.object(paired, "create_rag", lambda _: rag):
            await paired.retrieve(INDEX, [query], parse)

        replay = paired.read(replay_file)["intervention"]
        original = paired.read(original_file)["accumulate"]
        if "error" in replay:
            raise ValueError(f"Replay error on {qid}: {replay}")
        if (replay["context"] is None) != (original["context"] is None):
            raise ValueError(f"Native context availability changed unexpectedly: {qid}")
        if original["context"] is not None:
            prefix = original["context"].split(SOURCE_MARKER, 1)[0]
            replay["context"] = prefix + SOURCE_MARKER + replay["context"].split(SOURCE_MARKER, 1)[1]

        orig_set = set(original["stages"]["sources"])
        new_list = replay["stages"]["sources"]
        added = sorted(set(new_list) - orig_set)
        if replay["context"] != original["context"]:
            replay["replacements"] = (
                [{"incoming": cid} for cid in added]
                if added
                else [{"incoming": new_list[0]}] if new_list else []
            )
        else:
            replay["replacements"] = []

        paired.write(target, {"original": original, "intervention": replay})
        if (idx + 1) % 25 == 0 or idx + 1 == len(queries):
            print(f"Completed {idx + 1}/{len(queries)} (qid={qid}, added={len(added)})", flush=True)


if __name__ == "__main__":
    queries = paired.verify_dev("dev_queries.json")
    asyncio.run(run_all(queries))
