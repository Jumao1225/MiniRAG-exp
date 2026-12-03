"""Recover the relationship vectors whose checkpoint save failed, without re-extraction."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['EMBEDDING_PROFILE'] = 'bge_m3'
import networkx as nx
from model_config import create_rag


async def main():
    root = Path(__file__).resolve().parents[1]
    work = root / "LiHua-World-qwen3b-fp16"
    doc = root / "dataset/LiHua-World/data/LiHua-World/week44/20261102_1200.txt"
    backup = root / "logs" / ("qwen_checkpoint_recovery_" + time.strftime("%Y%m%d_%H%M%S"))
    backup.mkdir()
    for file in work.iterdir():
        if file.suffix in (".json", ".graphml"):
            shutil.copy2(file, backup / file.name)
    doc_id = "doc-" + hashlib.md5(doc.read_text(encoding="utf-8").strip().replace("\x00", "").encode()).hexdigest()
    chunks = json.loads((work / "kv_store_text_chunks.json").read_text(encoding="utf-8"))
    chunk_ids = {key for key, value in chunks.items() if value["full_doc_id"] == doc_id}
    graph = nx.read_graphml(work / "graph_chunk_entity_relation.graphml")
    records = {}
    for source, target, data in graph.edges(data=True):
        if not any(key in data.get("source_id", "") for key in chunk_ids):
            continue
        source, target = sorted((source, target))
        key = "rel-" + hashlib.md5((source + target).encode()).hexdigest()
        records[key] = {"src_id": source, "tgt_id": target,
                        "content": data["keywords"] + " " + source + " " + target + " " + data["description"]}
    if len(records) != 5:
        raise RuntimeError(f"Expected five affected relationships, got {len(records)}")
    manifest = {"document": str(doc), "doc_id": doc_id, "chunk_ids": sorted(chunk_ids),
                "relationship_ids": sorted(records), "backup": str(backup),
                "method": "Re-embed only affected persisted graph edges using unchanged BGE-M3 and original content template; no LLM extraction or graph weight changes."}
    (backup / "recovery_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rag = create_rag(str(work))
    await rag.relationships_vdb.upsert(records)
    await rag.relationships_vdb.index_done_callback()
    saved = json.loads((work / "vdb_relationships.json").read_text(encoding="utf-8"))
    if not set(records).issubset({row["__id__"] for row in saved["data"]}):
        raise RuntimeError("Recovered relationship IDs missing after save")
    (backup / "recovery_complete.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Recovered five relationship vectors; all original checkpoints backed up in", backup, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
