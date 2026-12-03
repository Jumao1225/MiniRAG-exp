"""Shared local embedding and OpenAI-compatible API configuration."""

import asyncio
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock
import time

import numpy as np
import torch
from dotenv import load_dotenv
from transformers import AutoModel, AutoTokenizer

from minirag import MiniRAG
from minirag.llm.openai import openai_complete_if_cache
from minirag.utils import EmbeddingFunc
from openai import RateLimitError, APIConnectionError, APITimeoutError

load_dotenv(
    Path(__file__).resolve().parents[1] / ".env",
    override=False, encoding="utf-8-sig",
)
_embedding_lock = Lock()
_api_lock = Lock()
_last_api_start = 0.0


def model_settings():
    profile = os.getenv("LLM_PROFILE", "default").strip().lower()
    if profile not in ("default", "qwen"):
        raise ValueError("LLM_PROFILE must be default or qwen")
    prefix = "QWEN_" if profile == "qwen" else ""
    settings = {name: os.getenv(prefix + name, "").strip() for name in (
        "MODEL_NAME", "MODEL_BASE_URL", "MODEL_API_KEY"
    )}
    missing = [prefix + name for name, value in settings.items() if not value]
    if missing:
        raise ValueError("Missing configuration: " + ", ".join(missing))
    if profile == "qwen":
        from urllib.parse import urlparse
        host = urlparse(settings["MODEL_BASE_URL"]).hostname
        if host:
            for key in ("NO_PROXY", "no_proxy"):
                hosts = os.getenv(key, "").split(",")
                if host not in hosts:
                    os.environ[key] = ",".join(filter(None, hosts + [host]))
    return settings


def _wait_api_slot():
    global _last_api_start
    with _api_lock:
        interval = float(os.getenv("LLM_REQUEST_INTERVAL", "6"))
        time.sleep(max(0.0, interval - (time.monotonic() - _last_api_start)))
        _last_api_start = time.monotonic()


@lru_cache(maxsize=1)
def load_embedding_model():
    settings = embedding_settings()
    model_path = settings["path"]
    device = settings["device"]
    if settings["profile"] == "minilm" and device == "cpu":
        torch.set_num_threads(int(os.getenv("MINILM_CPU_THREADS", "4")))
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model = AutoModel.from_pretrained(model_path, local_files_only=True)
    model.to(device).eval()
    return tokenizer, model


def embedding_settings():
    qwen = os.getenv("LLM_PROFILE", "default").strip().lower() == "qwen"
    profile = os.getenv("EMBEDDING_PROFILE", os.getenv(
        "QWEN_EMBEDDING_PROFILE", "bge_m3") if qwen else "bge_m3").strip().lower()
    if profile == "minilm":
        return {"profile": profile, "path": os.environ["MINILM_EMBEDDING_MODEL_PATH"],
                "device": os.getenv("MINILM_EMBEDDING_DEVICE", "cpu"),
                "dimension": 384, "max_tokens": 1000, "input_tokens": 512,
                "pooling": "original_hf_embed_mean"}
    if profile != "bge_m3":
        raise ValueError("EMBEDDING_PROFILE must be bge_m3 or minilm")
    return {"profile": profile, "path": os.environ["EMBEDDING_MODEL_PATH"],
            "device": os.getenv("EMBEDDING_DEVICE", "cpu"), "dimension": 1024,
            "max_tokens": int(os.getenv("EMBEDDING_MAX_TOKENS", "8192")),
            "input_tokens": int(os.getenv("EMBEDDING_MAX_TOKENS", "8192")),
            "pooling": "normalized_cls"}


def validate_embedding_index(working_dir):
    import json
    settings = embedding_settings()
    for path in Path(working_dir).glob("vdb_*.json"):
        stored = json.loads(path.read_text(encoding="utf-8"))
        if stored.get("embedding_dim") != settings["dimension"]:
            raise ValueError(
                f"Embedding dimension mismatch in {path}: stored "
                f"{stored.get('embedding_dim')}, selected {settings['dimension']}. "
                "Use a new working directory; do not reuse a BGE index for MiniLM."
            )


def default_working_dir():
    if embedding_settings()["profile"] == "minilm":
        return "./LiHua-World-qwen3b-minilm"
    return "./LiHua-World-bge-m3"


def _encode(texts):
    settings = embedding_settings()
    with _embedding_lock:
        tokenizer, model = load_embedding_model()
        inputs = tokenizer(
            texts, padding=True, truncation=True,
            max_length=settings["input_tokens"],
            return_tensors="pt",
        ).to(model.device)
        with torch.inference_mode():
            if settings["profile"] == "minilm":
                # Match this repository's original hf_embed exactly: input IDs
                # only, unmasked mean pooling, without explicit normalization.
                # SentenceTransformer's masked mean is a different protocol.
                vectors = model(inputs["input_ids"]).last_hidden_state.mean(dim=1)
            else:
                vectors = model(**inputs).last_hidden_state[:, 0]
                vectors = torch.nn.functional.normalize(vectors, p=2, dim=1)
        return vectors.cpu().float().numpy()


async def local_embed(texts):
    if not texts:
        return np.empty((0, embedding_settings()["dimension"]), dtype=np.float32)
    return await asyncio.to_thread(_encode, texts)


async def api_complete(prompt, system_prompt=None, history_messages=None, **kwargs):
    settings = model_settings()
    if (os.getenv("LLM_PROFILE") == "qwen" and
            os.getenv("QWEN_REPO_GENERATION") == "1"):
        # hf_model_if_cache caps generation at 512; the remaining sampling
        # defaults come from the official Qwen generation_config.json.
        kwargs.setdefault("max_tokens", 512)
        kwargs.setdefault("temperature", 0.7)
        kwargs.setdefault("top_p", 0.8)
        kwargs.setdefault("extra_body", {"top_k": 20, "repeat_penalty": 1.05})
    attempt = 0
    while True:
        await asyncio.to_thread(_wait_api_slot)
        try:
            return await openai_complete_if_cache(
                settings["MODEL_NAME"], prompt,
                system_prompt=system_prompt, history_messages=history_messages or [],
                api_key=settings["MODEL_API_KEY"],
                base_url=settings["MODEL_BASE_URL"], **kwargs,
            )
        except RateLimitError:
            if attempt == 3:
                raise
            await asyncio.sleep(30 * (attempt + 1))
            attempt += 1
        except (APIConnectionError, APITimeoutError):
            print("API connection interrupted; retrying in 30 seconds.", flush=True)
            await asyncio.sleep(30)


def create_rag(working_dir):
    qwen_profile = os.getenv("LLM_PROFILE", "default").strip().lower() == "qwen"
    validate_embedding_index(working_dir)
    embedding = embedding_settings()
    return MiniRAG(
        working_dir=str(Path(working_dir).resolve()),
        llm_model_func=api_complete,
        llm_model_name=model_settings()["MODEL_NAME"],
        llm_model_max_token_size=(200 if os.getenv("QWEN_REPO_GENERATION") == "1"
                                  else 32768),
        llm_model_max_async=int(os.getenv(
            "QWEN_LLM_MAX_ASYNC" if qwen_profile else "LLM_MAX_ASYNC", "16"
        )),
        embedding_func_max_async=int(os.getenv("EMBEDDING_MAX_ASYNC", "1")),
        embedding_batch_num=int(os.getenv("EMBEDDING_BATCH_SIZE", "4")),
        embedding_func=EmbeddingFunc(
            embedding_dim=embedding["dimension"],
            max_token_size=embedding["max_tokens"],
            func=local_embed,
        ),
    )
