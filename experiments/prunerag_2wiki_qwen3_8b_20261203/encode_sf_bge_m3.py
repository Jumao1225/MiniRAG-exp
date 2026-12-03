"""Encode corpus_passages.json using SiliconFlow BAAI/bge-m3 API (1024-dim, L2-normalized)."""

import json
import os
from pathlib import Path
import time

from dotenv import load_dotenv
import numpy as np
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(__file__).resolve().parent / "data"


def main():
    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    client = OpenAI(
        api_key=os.environ["SILICONFLOW_MODEL_API_KEY"],
        base_url=os.environ["SILICONFLOW_MODEL_BASE_URL"],
    )
    corpus = json.loads((DATA_DIR / "corpus_passages.json").read_text(encoding="utf-8"))
    texts = [f"{p['title']}: {p['text']}"[:4000] for p in corpus]
    out = DATA_DIR / "corpus_emb_sf_bge_m3.npy"
    if out.exists():
        arr = np.load(out)
        if arr.shape[0] == len(texts):
            print(f"[CACHE] Reusing {out} shape={arr.shape}", flush=True)
            return

    print(f"[SF-BGE-M3] Encoding {len(texts)} passages via SiliconFlow BAAI/bge-m3 ...", flush=True)
    t0 = time.monotonic()
    vecs = []
    batch_size = 32
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        for attempt in range(5):
            try:
                resp = client.embeddings.create(model="BAAI/bge-m3", input=batch)
                embs = [d.embedding for d in sorted(resp.data, key=lambda x: x.index)]
                vecs.extend(embs)
                break
            except Exception as e:
                wait = 2 * (attempt + 1)
                print(f"  [RETRY {attempt+1}] batch {i}: {e}; sleep {wait}s", flush=True)
                time.sleep(wait)
        else:
            raise RuntimeError(f"Failed encoding batch {i}")
        if (i // batch_size) % 10 == 0 or i + batch_size >= len(texts):
            print(f"  encoded {min(i + batch_size, len(texts))}/{len(texts)} ({time.monotonic() - t0:.1f}s)", flush=True)

    mat = np.array(vecs, dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    mat = mat / np.clip(norms, 1e-9, None)
    np.save(out, mat)
    print(f"[SF-BGE-M3] Saved {out} shape={mat.shape} in {time.monotonic() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
