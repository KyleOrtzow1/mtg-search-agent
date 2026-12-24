"""Turn text into vectors through OpenRouter, so cards can be found by meaning."""

import asyncio
import base64

import httpx
import numpy as np

from app.cards.index import Vector
from app.config import Settings
from app.search.model_api import OPENROUTER_URL, ModelAPIError, post_json

_TEXTS_PER_REQUEST = 256
_MAX_CONCURRENCY = 8


def _decode(raw: str | list[float]) -> Vector:
    if isinstance(raw, str):
        return np.frombuffer(base64.b64decode(raw), dtype="<f4").astype(np.float32)
    return np.array(raw, dtype=np.float32)


def _shorten(vectors: Vector, dimensions: int) -> Vector:
    """Keep the leading dimensions, which this kind of model is trained to allow."""
    vectors = vectors[:, :dimensions]
    lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
    return (vectors / np.maximum(lengths, 1e-12)).astype(np.float32)


async def embed(texts: list[str], http: httpx.AsyncClient, settings: Settings) -> Vector:
    """One unit-length row per text. Raises ModelAPIError if any part fails."""
    semaphore = asyncio.Semaphore(_MAX_CONCURRENCY)

    async def _embed(chunk: list[str]) -> Vector:
        async with semaphore:
            reply = await post_json(
                http,
                f"{OPENROUTER_URL}/embeddings",
                headers={"Authorization": f"Bearer {settings.decision_api_key}"},
                payload={
                    "model": settings.embedding_model,
                    "input": chunk,
                    "dimensions": settings.embedding_dimensions,
                    "encoding_format": "base64",
                },
                timeout_seconds=settings.embedding_timeout_seconds,
                max_retries=settings.embedding_max_retries,
                backoff_seconds=settings.model_retry_backoff_seconds,
            )
        try:
            rows = sorted(reply.body["data"], key=lambda row: row["index"])
            vectors = np.stack([_decode(row["embedding"]) for row in rows])
        except (KeyError, TypeError, ValueError) as exc:
            raise ModelAPIError(f"Unreadable embedding reply: {exc!r}") from exc
        if len(vectors) != len(chunk) or vectors.shape[1] < settings.embedding_dimensions:
            raise ModelAPIError(f"Unexpected embedding shape {vectors.shape}")
        return _shorten(vectors, settings.embedding_dimensions)

    chunks = [texts[i : i + _TEXTS_PER_REQUEST] for i in range(0, len(texts), _TEXTS_PER_REQUEST)]
    if not chunks:
        return np.zeros((0, settings.embedding_dimensions), np.float32)
    return np.concatenate(await asyncio.gather(*[_embed(c) for c in chunks]))
