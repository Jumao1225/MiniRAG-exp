"""Offline CPU smoke check for the original MiniRAG MiniLM embedding path."""
import asyncio
import json
import os
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[1]
os.environ['LLM_PROFILE'] = 'qwen'
os.environ['EMBEDDING_PROFILE'] = 'minilm'
os.environ.setdefault('MINILM_EMBEDDING_MODEL_PATH', str(ROOT/'models/all-MiniLM-L6-v2'))
os.environ['MINILM_EMBEDDING_DEVICE'] = 'cpu'

import numpy as np
import psutil
import torch
from model_config import local_embed, load_embedding_model, validate_embedding_index, embedding_settings


async def main():
    torch.set_num_threads(4)
    proc=psutil.Process()
    started=time.perf_counter()
    tokenizer, model=load_embedding_model()
    load_seconds=time.perf_counter()-started
    texts=['Li Hua drinks coffee.', 'Wolfgang recommends playing a song on Sunday.']
    await local_embed(texts)
    started=time.perf_counter()
    vectors=await local_embed(texts)
    seconds=time.perf_counter()-started
    assert vectors.shape==(2,384) and np.isfinite(vectors).all()
    # Verify equivalence with the existing repository reference, not a new pooling recipe.
    from minirag.llm.hf import hf_embed
    reference=await hf_embed(texts,tokenizer,model)
    np.testing.assert_allclose(vectors,reference,rtol=1e-5,atol=1e-6)
    assert (await local_embed([])).shape==(0,384)
    assert (await local_embed(['word '*800])).shape==(1,384)
    blocked=False
    try:
        validate_embedding_index(ROOT/'LiHua-World-qwen3b-fp16')
    except ValueError as exc:
        assert 'dimension mismatch' in str(exc)
        blocked=True
    assert blocked, 'Old 1024-dimensional index must be rejected'
    result={'device':'cpu','parameters':sum(p.numel() for p in model.parameters()),
            'load_seconds':load_seconds,'two_short_texts_seconds':seconds,
            'process_rss_mib':round(proc.memory_info().rss/2**20,1),
            'available_ram_gib':round(psutil.virtual_memory().available/2**30,2),
            'shape':list(vectors.shape),'matches_original_hf_embed':True,
            'long_input_truncation_ok':True,'old_bge_index_rejected':True,
            'settings':embedding_settings()}
    path=ROOT/'logs/minilm_cpu_check.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    asyncio.run(main())
