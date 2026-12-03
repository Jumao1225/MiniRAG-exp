"""Deterministic, local-only E0 audit and grouped problem split.

The selector-facing dev_queries contains no evaluation labels. Gold matching
uses exact text or whitespace deletion only, never semantic/fuzzy matching.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import re
import unicodedata

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
DATA = ROOT / "dataset/MultiHop-RAG"
SEED = 20261109
TARGETS = {"inference_query": 128, "comparison_query": 134,
           "temporal_query": 91, "null_query": 47}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def frozen_write(path, value):
    content = dump_bytes(value)
    if path.exists():
        if path.read_bytes() != content:
            raise RuntimeError(f"Refusing to overwrite different frozen artifact: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def occurrences(text, needle):
    if not needle:
        return []
    starts, offset = [], 0
    while (pos := text.find(needle, offset)) >= 0:
        starts.append([pos, pos + len(needle)])
        offset = pos + 1
    return starts


def strip_space_map(text):
    positions = [i for i, char in enumerate(text) if not char.isspace()]
    return "".join(text[i] for i in positions), positions


def match_fact(body, fact):
    if not fact.strip():
        return "unmatched", []
    exact = occurrences(body, fact)
    normalized_body, positions = strip_space_map(body)
    normalized_fact, _ = strip_space_map(fact)
    normalized = occurrences(normalized_body, normalized_fact)
    spans = sorted({(positions[a], positions[b-1] + 1) for a, b in normalized})
    if exact:
        # Include any additional whitespace-variant occurrences as valid witnesses.
        return "exact", [list(s) for s in sorted(set(map(tuple, exact)) | set(spans))]
    if spans:
        return "whitespace_normalized", [list(s) for s in spans]
    return "unmatched", []


def normalized_question(question):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", question).casefold()))


class DSU:
    def __init__(self, size):
        self.parent = list(range(size))

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def make_groups(queries, evidence_doc_sets):
    dsu = DSU(len(queries))
    normalized = [normalized_question(q["query"]) for q in queries]
    token_sets = [set(q.split()) for q in normalized]
    reasons = Counter()
    edges = []
    for name, keys in [("normalized_question", normalized),
                       ("same_nonempty_evidence_doc_set", evidence_doc_sets)]:
        first = {}
        for i, key in enumerate(keys):
            if not key:
                continue  # In particular, do not group all null questions.
            if key in first:
                dsu.union(i, first[key])
                reasons[name] += 1
                edges.append([str(first[key]), str(i), name])
            else:
                first[key] = i
    # Explicit conservative lexical rule; does not certify semantic equivalence.
    for i, left in enumerate(token_sets):
        for j in range(i):
            right = token_sets[j]
            if not left or min(len(left), len(right)) / max(len(left), len(right)) < .90:
                continue
            overlap = len(left & right)
            if overlap / (len(left) + len(right) - overlap) >= .90:
                dsu.union(i, j)
                reasons["token_set_jaccard_ge_0.90"] += 1
                edges.append([str(j), str(i), "token_set_jaccard_ge_0.90"])
    groups = defaultdict(list)
    for i in range(len(queries)):
        groups[dsu.find(i)].append(i)
    return list(groups.values()), dict(reasons), edges


def split_groups(queries, groups, forced_ids=range(10), targets=TARGETS):
    rng = random.Random(SEED)
    order = list(range(len(groups)))
    rng.shuffle(order)
    group_counts = [Counter(queries[i]["question_type"] for i in group) for group in groups]
    forced = set(forced_ids)
    selected = {g for g, group in enumerate(groups) if forced.intersection(group)}
    counts = Counter()
    for g in selected:
        counts.update(group_counts[g])

    def objective(c):
        return sum(((c[t] - n) ** 2) / n for t, n in targets.items())

    # Visit randomized groups instead of maximizing gain across all groups:
    # the latter systematically privileges large evidence clusters.
    for chosen in order:
        if chosen in selected:
            continue
        if objective(counts + group_counts[chosen]) < objective(counts):
            selected.add(chosen)
            counts.update(group_counts[chosen])
    dev = sorted(i for g in selected for i in groups[g])
    test = sorted(set(range(len(queries))) - set(dev))
    assert forced <= set(dev)
    assert set(dev).isdisjoint(test) and len(dev) + len(test) == len(queries)
    assert all(set(g) <= set(dev) or set(g) <= set(test) for g in groups)
    return dev, test


def run(out):
    paths = {"corpus": DATA / "raw/corpus.json", "queries": DATA / "raw/MultiHopRAG.json",
             "document_manifest": DATA / "document_manifest.json",
             "prepared_queries": DATA / "qa/prepared_queries.json"}
    sources = {key: {"path": p.relative_to(ROOT).as_posix(), "sha256": sha(p)}
               for key, p in paths.items()}
    corpus, queries = read(paths["corpus"]), read(paths["queries"])
    manifest, prepared = read(paths["document_manifest"]), read(paths["prepared_queries"])
    assert len({r["url"] for r in corpus}) == len(corpus), "Duplicate corpus URL"
    assert len({r["url"] for r in manifest}) == len(manifest), "Duplicate manifest URL"
    assert len({r["id"] for r in manifest}) == len(manifest), "Duplicate document ID"
    by_url = {r["url"]: r for r in corpus}
    by_manifest = {r["url"]: r for r in manifest}
    assert set(by_url) == set(by_manifest), "Corpus and manifest URL sets differ"
    assert len(queries) == len(prepared)
    derived_sources = []
    for row in manifest:
        file = DATA / row["file"]
        text = file.read_text(encoding="utf-8")
        body = by_url[row["url"]]["body"]
        assert body in text, f"Derived document changed body: {row['id']}"
        assert by_url[row["url"]]["title"] == row["title"]
        derived_sources.append({"doc_id": row["id"], "file": row["file"], "sha256": sha(file)})
    evaluations, doc_sets, all_modes = [], [], Counter()
    for i, query in enumerate(queries):
        evidence = []
        for item in query["evidence_list"]:
            assert item["url"] in by_url, f"Unmapped evidence URL at qid {i}"
            body = by_url[item["url"]]["body"]
            mode, spans = match_fact(body, item["fact"])
            all_modes[mode] += 1
            for a, b in spans:
                assert strip_space_map(body[a:b])[0] == strip_space_map(item["fact"])[0]
            evidence.append({"doc_id": by_manifest[item["url"]]["id"], "url": item["url"],
                             "fact": item["fact"], "match_mode": mode, "spans": spans})
        doc_set = tuple(sorted({e["doc_id"] for e in evidence}))
        doc_sets.append(doc_set)
        p = prepared[i]
        assert str(p["id"]) == str(i) and p["question"] == query["query"]
        assert p["answer"] == query["answer"] and p["type"] == query["question_type"]
        assert set(p["evidence_doc_ids"]) == set(doc_set)
        evaluations.append({"qid": str(i), "question_type": query["question_type"],
                            "answer": query["answer"], "unique_doc_ids": list(doc_set), "evidence": evidence})
    groups, reasons, edges = make_groups(queries, doc_sets)
    dev, test = split_groups(queries, groups)
    group_ids = {str(i): f"group_{min(group):04d}" for group in groups for i in group}
    dev_docs = set(d for i in dev for d in doc_sets[i])
    test_docs = set(d for i in test for d in doc_sets[i])
    summary = {}
    for name, ids in [("all", list(range(len(queries)))), ("dev", dev), ("test", test)]:
        rows = [evaluations[i] for i in ids]
        evidence = [e for r in rows for e in r["evidence"]]
        nonnull = [r for r in rows if r["question_type"] != "null_query"]
        summary[name] = {"questions": len(ids),
                        "types": dict(Counter(r["question_type"] for r in rows)),
                        "evidence_entries": len(evidence),
                        "fact_match_modes": dict(Counter(e["match_mode"] for e in evidence)),
                        "nonnull_questions": len(nonnull),
                        "all_facts_mappable_nonnull_questions": sum(all(e["spans"] for e in r["evidence"]) for r in nonnull),
                        "facts_with_multiple_occurrences": sum(len(e["spans"]) > 1 for e in evidence)}
    rules = {"seed": SEED, "targets": TARGETS, "forced_dev_ids": list(map(str, range(10))),
             "grouping": ["NFKC/casefold Unicode word-token normalized question equality",
                          "identical nonempty set of evidence document IDs (all types)",
                          "word-token set Jaccard >= 0.90; transitive connected components"],
             "allocation": "forced groups then one seeded random group-order pass, accept only if squared type deficit / target decreases; never split groups",
             "null_empty_evidence_sets_grouped": False,
             "limitations": ["Lexical near-duplicate grouping is conservative; not verified event grouping.",
                             "Shared documents may cross partitions; this is question holdout, not unseen-document or event generalization.",
                             "Gold labels are used only for split stratification/grouping and evaluation; selector inputs omit all labels."]}
    split = {"status": "FROZEN", "rules": rules, "sources": sources,
             "dev_ids": list(map(str, dev)), "test_ids": list(map(str, test)),
             "group_ids": group_ids, "group_count": len(groups),
             "largest_group_size": max(map(len, groups)), "grouping_edges_by_rule": reasons,
             "partition_summary": summary,
             "source_overlap": {"dev_unique_documents": len(dev_docs), "test_unique_documents": len(test_docs),
                                "shared_documents": len(dev_docs & test_docs)}}
    audit = {"status": "VERIFIED_LOCAL_MAPPING", "corpus_documents": len(corpus),
             "manifest_documents": len(manifest), "unique_corpus_urls": len(by_url),
             "derived_documents_body_preserved": len(derived_sources),
             "prepared_query_mapping_matches": len(queries), "sources": sources,
             "partition_summary": summary,
             "span_definition": "raw corpus body Python Unicode character offsets [start,end), including all exact/whitespace-normalized occurrences",
             "matching": "Exact match; also whitespace-deletion-only matching with coordinate restoration. No punctuation/case normalization or semantic match.",
             "evidence_entry_count_distribution": dict(Counter(len(q["evidence_list"]) for q in queries)),
             "unique_evidence_doc_count_distribution": dict(Counter(map(len, doc_sets)))}
    artifacts = {
        "split_manifest.json": split,
        "data_audit.json": audit,
        "data_audit_details.json": {"evaluation_rows": evaluations, "derived_sources": derived_sources,
                                    "grouping_edges": edges},
        "dev_queries.json": [{"qid": str(i), "question": queries[i]["query"]} for i in dev],
        "dev_evaluation.json": [evaluations[i] for i in dev],
    }
    for name, value in artifacts.items():
        frozen_write(out / name, value)
    frozen_write(out / "seal.json", {"source_hashes": sources, "prepare_data_sha256": sha(Path(__file__)),
                                   "artifacts": {name: sha(out / name) for name in artifacts}})
    print(json.dumps({"out": str(out), "partitions": summary,
                      "groups": len(groups), "largest_group": max(map(len, groups)),
                      "source_overlap": split["source_overlap"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=BASE / "runs/v1/data")
    run(parser.parse_args().out)
