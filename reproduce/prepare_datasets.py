"""Prepare downloaded datasets without model calls or third-party dependencies."""
import csv
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "dataset"


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def save_qa(folder, rows):
    folder.mkdir(parents=True, exist_ok=True)
    save_json(folder / "prepared_queries.json", rows)
    for name, selected in [("query_set.csv", rows), ("smoke_10.csv", rows[:10])]:
        # Preserve the original LiHua CSV; its full query CSV is already provided.
        if name == "query_set.csv" and (folder / name).exists():
            continue
        with (folder / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["ID", "Question", "Gold Answer", "Type", "Evidence"])
            writer.writeheader()
            for row in selected:
                writer.writerow({"ID": row["id"], "Question": row["question"],
                                 "Gold Answer": row["answer"], "Type": row["type"],
                                 "Evidence": json.dumps(row["evidence"], ensure_ascii=False)})


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    lihua = DATASETS / "LiHua-World"
    archive = lihua / "data" / "LiHuaWorld.zip"
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None, "Corrupt LiHua archive"
        target = (lihua / "data").resolve()
        for entry in z.infolist():
            destination = (target / entry.filename).resolve()
            if not destination.is_relative_to(target):
                raise ValueError("Unsafe archive member")
        z.extractall(target)
    ldocs = sorted((lihua / "data" / "LiHua-World").rglob("*.txt"))
    assert len(ldocs) == 442
    for path in ldocs:
        assert path.read_text(encoding="utf-8").strip()
    lraw = json.loads((lihua / "qa" / "query_set.json").read_text(encoding="utf-8"))
    lrows = [{"id": key, "question": row["question"], "answer": row["answer"],
              "type": row["type"], "evidence": row["evidence"]} for key, row in lraw.items()]
    assert len(lrows) == 637
    save_qa(lihua / "qa", lrows)

    multi = DATASETS / "MultiHop-RAG"
    corpus_path = multi / "raw" / "corpus.json"
    query_path = multi / "raw" / "MultiHopRAG.json"
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    queries = json.loads(query_path.read_text(encoding="utf-8"))
    assert len(corpus) == 609 and len(queries) == 2556
    data = multi / "data"
    data.mkdir(parents=True, exist_ok=True)
    urls = {}
    documents = []
    for idx, doc in enumerate(corpus):
        doc_id = f"doc_{idx:04d}"
        assert doc["body"].strip() and doc["url"] not in urls
        urls[doc["url"]] = doc_id
        metadata = "\n".join(f"{key}: {doc.get(key) or ''}" for key in
                             ["title", "author", "source", "published_at", "category", "url"])
        (data / f"{doc_id}.txt").write_text(metadata + "\n\n" + doc["body"], encoding="utf-8")
        documents.append({"id": doc_id, "file": f"data/{doc_id}.txt", "url": doc["url"], "title": doc["title"]})
    rows = []
    for idx, query in enumerate(queries):
        evidence = query["evidence_list"]
        missing = [item["url"] for item in evidence if item["url"] not in urls]
        assert not missing, f"Missing evidence documents: {missing}"
        rows.append({"id": str(idx), "question": query["query"], "answer": query["answer"],
                     "type": query["question_type"], "evidence": evidence,
                     "evidence_doc_ids": list(dict.fromkeys(urls[item["url"]] for item in evidence))})
    save_json(multi / "document_manifest.json", documents)
    save_qa(multi / "qa", rows)

    datasets = {}
    for name, qrows, count, source, inputs in [
        ("LiHua-World", lrows, len(ldocs), "https://github.com/HKUDS/MiniRAG", [archive, lihua / "qa" / "query_set.json"]),
        ("MultiHop-RAG", rows, len(corpus), "https://huggingface.co/datasets/yixuantt/MultiHopRAG", [corpus_path, query_path]),
    ]:
        datasets[name] = {"documents": count, "queries": len(qrows),
                          "types": dict(Counter(row["type"] for row in qrows)),
                          "source": source,
                          "sha256": {str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in inputs}}
    save_json(DATASETS / "dataset_manifest.json", datasets)
    save_json(DATASETS / "dataset_config.json", {
        "path_base": "repository_root",
        "datasets": {name: {"datapath": f"dataset/{name}/data/" + ("LiHua-World/" if name == "LiHua-World" else ""),
                             "querypath": f"dataset/{name}/qa/query_set.csv",
                             "smoke_querypath": f"dataset/{name}/qa/smoke_10.csv",
                             "evidence_querypath": f"dataset/{name}/qa/prepared_queries.json",
                             "workingdir": f"rag_storage/{name}",
                             "outputpath": f"logs/{name}_output.csv"} for name in datasets}})
    (ROOT / "logs").mkdir(exist_ok=True)
    print(json.dumps(datasets, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
