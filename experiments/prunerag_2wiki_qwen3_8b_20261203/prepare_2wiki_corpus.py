"""Prepare a deterministic 200-query stratified 2WikiMultiHopQA dev benchmark + dense vector index.

Streams the first 2,000 rows of FlashRAG 2wikimultihopqa/dev.jsonl (~8 MB, cached locally),
samples 200 queries stratified across all 4 question types (50 each of compositional,
comparison, inference, bridge_comparison), deduplicates all context passages into a unified
passage corpus, and encodes them with local embedding model (all-MiniLM-L6-v2 or bge-m3)
into a normalized float32 numpy matrix for fast, deterministic cosine-similarity retrieval.
"""

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import random
import time
import urllib.request

from dotenv import load_dotenv
import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
EXP_DIR = Path(__file__).resolve().parent
DATA_DIR = EXP_DIR / "data"
RAW_PATH = DATA_DIR / "2wiki_dev_2000.jsonl"

DOWNLOAD_URLS = [
    "https://hf-mirror.com/datasets/RUC-NLPIR/FlashRAG_datasets/resolve/main/2wikimultihopqa/dev.jsonl",
    "https://huggingface.co/datasets/RUC-NLPIR/FlashRAG_datasets/resolve/main/2wikimultihopqa/dev.jsonl",
]


def download_dev_jsonl(max_lines: int = 2000):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if RAW_PATH.exists() and RAW_PATH.stat().st_size > 1_000_000:
        print(f"[CACHE] Using existing {RAW_PATH} ({RAW_PATH.stat().st_size:,} bytes)", flush=True)
        return
    last_err = None
    for url in DOWNLOAD_URLS:
        try:
            print(f"[DOWNLOAD] Streaming first {max_lines} rows from {url} ...", flush=True)
            t0 = time.monotonic()
            tmp = RAW_PATH.with_suffix(".tmp")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            count = 0
            total_bytes = 0
            with urllib.request.urlopen(req, timeout=30) as resp, tmp.open("wb") as out:
                while count < max_lines:
                    line = resp.readline()
                    if not line:
                        break
                    out.write(line)
                    total_bytes += len(line)
                    count += 1
                    if count % 400 == 0:
                        print(f"  streamed {count}/{max_lines} rows ({total_bytes/1e6:.2f} MB, {time.monotonic()-t0:.1f}s)", flush=True)
            os.replace(tmp, RAW_PATH)
            print(f"[DOWNLOAD] Saved {count} rows to {RAW_PATH} ({total_bytes:,} bytes, {time.monotonic()-t0:.1f}s)", flush=True)
            return
        except Exception as e:
            last_err = e
            print(f"[WARN] Failed {url}: {e}", flush=True)
    raise RuntimeError(f"Failed to download 2WikiMultiHopQA dev.jsonl: {last_err}")


def build_subset_and_corpus(n_total: int = 200, seed: int = 42):
    by_type = defaultdict(list)
    with RAW_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            qtype = (obj.get("metadata") or {}).get("type", "unknown")
            by_type[qtype].append(obj)

    print("[STATS] Streamed pool distribution:", {k: len(v) for k, v in sorted(by_type.items())}, flush=True)

    rng = random.Random(seed)
    target_types = ["compositional", "comparison", "inference", "bridge_comparison"]
    per_type = n_total // len(target_types)
    selected = []
    for t in target_types:
        pool = list(by_type[t])
        rng.shuffle(pool)
        selected.extend(pool[:per_type])
    rng.shuffle(selected)

    queries = []
    title_to_text = {}
    for idx, obj in enumerate(selected):
        meta = obj.get("metadata") or {}
        ctx = meta.get("context") or {}
        titles = ctx.get("title") or []
        contents = ctx.get("content") or []
        for title, sents in zip(titles, contents):
            title_clean = str(title).strip()
            if isinstance(sents, list):
                body = " ".join(str(s).strip() for s in sents if str(s).strip())
            else:
                body = str(sents).strip()
            if not title_clean or not body:
                continue
            if title_clean not in title_to_text or len(body) > len(title_to_text[title_clean]):
                title_to_text[title_clean] = body

        sf = meta.get("supporting_facts") or {}
        gold_titles = sorted({str(t).strip() for t in (sf.get("title") or []) if str(t).strip()})
        queries.append(
            {
                "qid": str(idx),
                "orig_id": obj.get("id", f"dev_{idx}"),
                "question": obj["question"].strip(),
                "golden_answers": [str(a).strip() for a in (obj.get("golden_answers") or []) if str(a).strip()],
                "question_type": meta.get("type", "unknown"),
                "gold_titles": gold_titles,
            }
        )

    corpus = [
        {"pid": pid, "title": title, "text": text}
        for pid, (title, text) in enumerate(sorted(title_to_text.items()))
    ]
    print(f"[SUBSET] Selected {len(queries)} queries ({per_type} per type), deduplicated corpus = {len(corpus)} passages", flush=True)

    (DATA_DIR / "queries_200.json").write_text(json.dumps(queries, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA_DIR / "corpus_passages.json").write_text(json.dumps(corpus, ensure_ascii=False, indent=2), encoding="utf-8")
    return queries, corpus


def encode_corpus(corpus: list[dict], emb_profile: str = "minilm", batch_size: int = 32):
    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    if emb_profile == "minilm":
        model_path = os.environ["MINILM_EMBEDDING_MODEL_PATH"]
        max_len = 512
    else:
        model_path = os.environ["EMBEDDING_MODEL_PATH"]
        max_len = 512

    emb_path = DATA_DIR / f"corpus_emb_{emb_profile}.npy"
    if emb_path.exists():
        arr = np.load(emb_path)
        if arr.shape[0] == len(corpus):
            print(f"[CACHE] Reusing existing embeddings {emb_path} shape={arr.shape}", flush=True)
            return emb_path

    torch.set_num_threads(int(os.getenv("MINILM_CPU_THREADS", "4")))
    print(f"[EMBED] Loading {emb_profile} from {model_path} ...", flush=True)
    t0 = time.monotonic()
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model = AutoModel.from_pretrained(model_path, local_files_only=True)
    model.eval()

    texts = [f"{p['title']}: {p['text']}" for p in corpus]
    vecs = []
    with torch.inference_mode():
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            inputs = tokenizer(batch, padding=True, truncation=True, max_length=max_len, return_tensors="pt")
            out = model(**inputs).last_hidden_state
            if emb_profile == "minilm":
                mask = inputs["attention_mask"].unsqueeze(-1).float()
                v = (out * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
            else:
                v = out[:, 0]
            v = torch.nn.functional.normalize(v, p=2, dim=1)
            vecs.append(v.cpu().float().numpy())
            if (i // batch_size) % 10 == 0:
                print(f"  encoded {min(i + batch_size, len(texts))}/{len(texts)} ({time.monotonic() - t0:.1f}s)", flush=True)

    mat = np.vstack(vecs).astype(np.float32)
    np.save(emb_path, mat)
    print(f"[EMBED] Saved {emb_path} shape={mat.shape} in {time.monotonic() - t0:.1f}s", flush=True)
    return emb_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--emb", choices=("minilm", "bge_m3"), default="minilm")
    ap.add_argument("--max-lines", type=int, default=2000)
    args = ap.parse_args()

    download_dev_jsonl(max_lines=args.max_lines)
    _, corpus = build_subset_and_corpus(n_total=args.n, seed=args.seed)
    encode_corpus(corpus, emb_profile=args.emb)


if __name__ == "__main__":
    main()
