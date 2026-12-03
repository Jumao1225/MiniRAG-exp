"""Download 2WikiMultiHopQA dev split, sample 200 queries, and build a local MiniLM dense index."""

from collections import Counter
import json
from pathlib import Path
import random
import time
import urllib.request

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "dataset/2WikiMultiHopQA"
EXP_DIR = Path(__file__).resolve().parent
DEV_JSONL = DATA_DIR / "dev.jsonl"
DEV_URL = "https://hf-mirror.com/datasets/RUC-NLPIR/FlashRAG_datasets/resolve/main/2wikimultihopqa/dev.jsonl"
MINILM_PATH = ROOT / "models/all-MiniLM-L6-v2"


def download_dev():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if DEV_JSONL.exists() and DEV_JSONL.stat().st_size > 50_000_000:
        print(f"[DATA] Using cached {DEV_JSONL} ({DEV_JSONL.stat().st_size / 1e6:.1f} MB)", flush=True)
        return
    print(f"[DATA] Downloading {DEV_URL} -> {DEV_JSONL} ...", flush=True)
    tmp = DEV_JSONL.with_suffix(".tmp")
    urllib.request.urlretrieve(DEV_URL, tmp)
    tmp.replace(DEV_JSONL)
    print(f"[DATA] Downloaded {DEV_JSONL.stat().st_size / 1e6:.1f} MB", flush=True)


def encode_texts(texts: list[str], batch_size: int = 64) -> np.ndarray:
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(str(MINILM_PATH), local_files_only=True)
    model = AutoModel.from_pretrained(str(MINILM_PATH), local_files_only=True)
    model.eval()
    embs = []
    t0 = time.monotonic()
    with torch.inference_mode():
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            inp = tokenizer(batch, padding=True, truncation=True, max_length=512, return_tensors="pt")
            out = model(**inp).last_hidden_state
            mask = inp["attention_mask"].unsqueeze(-1).float()
            vec = (out * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
            vec = torch.nn.functional.normalize(vec, p=2, dim=1)
            embs.append(vec.cpu().float().numpy())
    arr = np.vstack(embs).astype(np.float32)
    print(f"[INDEX] Encoded {len(texts)} passages -> {arr.shape} in {time.monotonic() - t0:.1f}s", flush=True)
    return arr


def main():
    download_dev()

    rows = []
    with DEV_JSONL.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    print(f"[DATA] Loaded {len(rows)} dev queries", flush=True)

    by_type: dict[str, list[dict]] = {}
    for r in rows:
        qtype = (r.get("metadata") or {}).get("type", "unknown")
        by_type.setdefault(qtype, []).append(r)
    print("[DATA] Full dev type distribution:", {k: len(v) for k, v in by_type.items()}, flush=True)

    # Balanced stratified sample of 200 queries across the 4 official 2WikiMultiHopQA types (50 each)
    rng = random.Random(42)
    sampled = []
    target_types = sorted(by_type.keys())
    per_type = 200 // len(target_types)
    for t in target_types:
        pool = list(by_type[t])
        rng.shuffle(pool)
        sampled.extend(pool[:per_type])
    rng.shuffle(sampled)

    queries = []
    corpus_map: dict[str, str] = {}
    for idx, r in enumerate(sampled):
        meta = r.get("metadata") or {}
        ctx = meta.get("context") or {}
        titles = ctx.get("title") or []
        sents_list = ctx.get("sentences") or []
        for title, sents in zip(titles, sents_list):
            t_clean = str(title).strip()
            text = " ".join(str(s).strip() for s in sents if str(s).strip())
            if t_clean and text:
                if t_clean not in corpus_map or len(text) > len(corpus_map[t_clean]):
                    corpus_map[t_clean] = text

        sf = meta.get("supporting_facts") or {}
        gold_titles = sorted({str(t).strip() for t in (sf.get("title") or []) if str(t).strip()})
        queries.append(
            {
                "qid": str(idx),
                "orig_id": r.get("id", f"q_{idx}"),
                "question": r["question"],
                "golden_answers": r["golden_answers"],
                "qtype": meta.get("type", "unknown"),
                "gold_titles": gold_titles,
            }
        )

    corpus = [
        {"doc_id": i, "title": title, "text": text, "full_text": f"{title}\n{text}"}
        for i, (title, text) in enumerate(sorted(corpus_map.items()))
    ]
    print(
        f"[DATA] Sampled {len(queries)} queries ({dict(Counter(q['qtype'] for q in queries))}) "
        f"-> {len(corpus)} unique Wikipedia passages",
        flush=True,
    )

    EXP_DIR.mkdir(parents=True, exist_ok=True)
    (EXP_DIR / "queries_200.json").write_text(json.dumps(queries, ensure_ascii=False, indent=2), encoding="utf-8")
    (EXP_DIR / "corpus.json").write_text(json.dumps(corpus, ensure_ascii=False), encoding="utf-8")

    embs = encode_texts([d["full_text"] for d in corpus])
    np.save(EXP_DIR / "corpus_emb.npy", embs)
    print(f"[DONE] Saved queries_200.json, corpus.json, corpus_emb.npy in {EXP_DIR}", flush=True)


if __name__ == "__main__":
    main()
