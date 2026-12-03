"""Re-embed existing BGE-M3 MiniRAG indexes into new MiniLM (384-dim) index directories.

Never modifies source indexes. Copies graph_chunk_entity_relation.graphml and kv_store_*.json
unchanged, then rebuilds the 4 NanoVectorDB files (vdb_chunks, vdb_entities, vdb_entities_name,
vdb_relationships) using reproduce.model_config's exact MiniLM encoder (all-MiniLM-L6-v2, 384-dim).
"""

import json
import os
from pathlib import Path
import shutil
import sys
import time

import networkx as nx
import numpy as np
import torch
from nano_vectordb import NanoVectorDB

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduce"))

os.environ["EMBEDDING_PROFILE"] = "minilm"
os.environ["MINILM_CPU_THREADS"] = os.getenv("MINILM_CPU_THREADS", "8")

from model_config import _encode, load_embedding_model, validate_embedding_index


def encode_batched(texts: list[str], batch_size: int = 32, label: str = "") -> np.ndarray:
    """Encode texts with MiniLM, sorting by length to minimize padding distortion & maximize CPU speed."""
    n = len(texts)
    if n == 0:
        return np.empty((0, 384), dtype=np.float32)

    # Sort indices by character length so each batch has nearly uniform token length
    order = sorted(range(n), key=lambda i: len(texts[i]))
    out = np.empty((n, 384), dtype=np.float32)
    t0 = time.monotonic()
    for start in range(0, n, batch_size):
        idxs = order[start : start + batch_size]
        batch_texts = [texts[i] for i in idxs]
        vecs = _encode(batch_texts)
        for pos, vec in zip(idxs, vecs):
            out[pos] = vec
        done = min(start + batch_size, n)
        if done == n or (start // batch_size) % 50 == 0:
            elapsed = time.monotonic() - t0
            rate = done / max(elapsed, 1e-6)
            print(f"  [{label}] {done}/{n} ({rate:.1f} items/s, {elapsed:.1f}s)", flush=True)
    return out


def write_vdb(dst_file: Path, records: list[dict], vectors: np.ndarray):
    """Write a NanoVectorDB JSON file with exact preserved metadata and 384-dim vectors."""
    if dst_file.exists():
        dst_file.unlink()
    db = NanoVectorDB(embedding_dim=384, storage_file=str(dst_file))
    payload = []
    for rec, vec in zip(records, vectors):
        item = dict(rec)
        item["__vector__"] = vec.astype(np.float32)
        payload.append(item)
    db.upsert(payload)
    db.save()


def reembed_index(src_dir: Path, dst_dir: Path, batch_size: int = 32):
    print(f"\n=== Re-embedding {src_dir} -> {dst_dir} ===", flush=True)
    dst_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy graph & kv stores unchanged
    for name in (
        "graph_chunk_entity_relation.graphml",
        "kv_store_doc_status.json",
        "kv_store_full_docs.json",
        "kv_store_llm_response_cache.json",
        "kv_store_text_chunks.json",
    ):
        src_file = src_dir / name
        dst_file = dst_dir / name
        if src_file.exists() and not dst_file.exists():
            shutil.copy2(src_file, dst_file)
            print(f"  Copied {name}", flush=True)

    # Load graph & chunks once
    t_load = time.monotonic()
    graph = nx.read_graphml(str(src_dir / "graph_chunk_entity_relation.graphml"))
    chunks_kv = json.loads((src_dir / "kv_store_text_chunks.json").read_text(encoding="utf-8"))
    print(
        f"  Loaded graph ({graph.number_of_nodes()} nodes, {graph.number_of_edges()} edges) "
        f"and {len(chunks_kv)} chunks in {time.monotonic() - t_load:.1f}s",
        flush=True,
    )

    # 2. vdb_chunks.json
    dst_chunks = dst_dir / "vdb_chunks.json"
    if not dst_chunks.exists():
        src_vdb = json.loads((src_dir / "vdb_chunks.json").read_text(encoding="utf-8"))
        records = src_vdb["data"]
        texts = [chunks_kv.get(r["__id__"], {}).get("content", "") for r in records]
        vecs = encode_batched(texts, batch_size=batch_size, label="vdb_chunks")
        write_vdb(dst_chunks, records, vecs)
    else:
        print("  vdb_chunks.json already exists, skipping.", flush=True)

    # 3. vdb_entities_name.json (content = entity_name)
    dst_ename = dst_dir / "vdb_entities_name.json"
    if not dst_ename.exists():
        src_vdb = json.loads((src_dir / "vdb_entities_name.json").read_text(encoding="utf-8"))
        records = src_vdb["data"]
        texts = [str(r.get("entity_name", "")) for r in records]
        vecs = encode_batched(texts, batch_size=batch_size * 2, label="vdb_entities_name")
        write_vdb(dst_ename, records, vecs)
    else:
        print("  vdb_entities_name.json already exists, skipping.", flush=True)

    # 4. vdb_entities.json (content = entity_name + " " + description)
    dst_ent = dst_dir / "vdb_entities.json"
    if not dst_ent.exists():
        src_vdb = json.loads((src_dir / "vdb_entities.json").read_text(encoding="utf-8"))
        records = src_vdb["data"]
        texts = []
        for r in records:
            ename = str(r.get("entity_name", ""))
            node = graph.nodes[ename] if ename in graph.nodes else {}
            desc = str(node.get("description", ""))
            texts.append(f"{ename} {desc}".strip())
        vecs = encode_batched(texts, batch_size=batch_size, label="vdb_entities")
        write_vdb(dst_ent, records, vecs)
    else:
        print("  vdb_entities.json already exists, skipping.", flush=True)

    # 5. vdb_relationships.json (content = keywords + " " + src_id + " " + tgt_id + " " + description)
    dst_rel = dst_dir / "vdb_relationships.json"
    if not dst_rel.exists():
        src_vdb = json.loads((src_dir / "vdb_relationships.json").read_text(encoding="utf-8"))
        records = src_vdb["data"]
        texts = []
        for r in records:
            s = str(r.get("src_id", ""))
            t = str(r.get("tgt_id", ""))
            edge = graph.get_edge_data(s, t) or graph.get_edge_data(t, s) or {}
            kw = str(edge.get("keywords", ""))
            desc = str(edge.get("description", ""))
            texts.append(f"{kw} {s} {t} {desc}".strip())
        vecs = encode_batched(texts, batch_size=batch_size, label="vdb_relationships")
        write_vdb(dst_rel, records, vecs)
    else:
        print("  vdb_relationships.json already exists, skipping.", flush=True)

    # Validate
    validate_embedding_index(str(dst_dir))
    print(f"=== Verified 384-dim MiniLM index at {dst_dir} ===", flush=True)


def main():
    torch.set_num_threads(int(os.getenv("MINILM_CPU_THREADS", "8")))
    load_embedding_model()

    targets = [
        (ROOT / "LiHua-World-bge-m3", ROOT / "LiHua-World-large-minilm"),
        (
            ROOT / "experiments/native_mini_multihop/index",
            ROOT / "experiments/native_mini_multihop/index_minilm",
        ),
    ]
    for src, dst in targets:
        reembed_index(src, dst, batch_size=32)


if __name__ == "__main__":
    main()
