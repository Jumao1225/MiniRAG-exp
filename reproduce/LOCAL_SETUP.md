# Local model configuration

Both reproduction scripts load the repository root `.env` through `model_config.py`.

```dotenv
MODEL_API_KEY=your-api-key
MODEL_BASE_URL=https://apihub.agnes-ai.com/v1
MODEL_NAME=agnes-2.5-flash
EMBEDDING_MODEL_PATH=D:/Assey/models/bge-m3
EMBEDDING_DEVICE=cpu
EMBEDDING_MAX_TOKENS=8192
EMBEDDING_MAX_ASYNC=1
EMBEDDING_BATCH_SIZE=4
LLM_MAX_ASYNC=1
LLM_REQUEST_INTERVAL=6
```

From the repository root:

```powershell
conda activate minirag
python reproduce/Step_0_index.py
python reproduce/Step_1_QA.py
```

Indexing uses normalized 1024-dimensional BGE-M3 CLS embeddings. The model loads
once per process, using only local files. The default storage directory is
`LiHua-World-bge-m3`; rebuild the index instead of reusing a 384-dimensional index.
LLM calls use the configured OpenAI-compatible API. `.env` is ignored by Git.
CUDA requires a CUDA-enabled PyTorch installation before setting
`EMBEDDING_DEVICE=cuda`.

LLM requests are spaced by at least 6 seconds for the configured free-tier API.
Rate-limit responses are retried up to three times with increasing delays.

## Qwen with the original MiniLM embedding model

The laptop CPU can run `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions).
The verified local download is in `models/all-MiniLM-L6-v2`. Qwen uses
`QWEN_EMBEDDING_PROFILE=minilm`; other LLM profiles keep the original BGE configuration.
`EMBEDDING_PROFILE=bge_m3` explicitly selects the old embedding when needed.
The MiniLM path follows the repository's `hf_embed` (input IDs only, unmasked
mean pooling), with tokenizer truncation at 512 wordpieces and the original
EmbeddingFunc metadata limit of 1000 tokens. This differs from the model card's
recommended attention-masked mean pooling; it is intentionally repository-faithful.

```powershell
cd D:\Assey\MiniRAG
conda activate minirag
$env:LLM_PROFILE = 'qwen'
$env:EMBEDDING_PROFILE = 'minilm'
python reproduce/check_minilm.py
# Configuration does not start indexing. Run these only to start a new experiment:
python reproduce/Step_0_index.py --workingdir ./LiHua-World-qwen3b-minilm
python reproduce/Step_1_QA.py --workingdir ./LiHua-World-qwen3b-minilm --outputpath ./logs/qwen3b_minilm_lihua.csv
# Or index, answer and self-evaluate automatically:
python reproduce/run_qwen_acc.py --embedding-profile minilm
```

The old `LiHua-World-qwen3b-fp16` index and its ACC are retained. A dimension
guard refuses to open 1024-dimensional BGE indexes with the 384-dimensional model.
Changing the embedding alone does not align the graph extractor, retrieval budget,
generation parameters or evaluator with the paper.
