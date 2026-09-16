"""Voyage AI embeddings over plain httpx (optional; the knowledge base falls back to full-text search)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Literal, Protocol

import httpx

log = logging.getLogger(__name__)

VOYAGE_URL = "https://api.voyageai.com/v1/embeddings"
EMBEDDING_DIMS = 1024  # matches kb_chunks.embedding vector(1024)


class Embedder(Protocol):
    def embed(self, texts: Sequence[str], input_type: Literal["query", "document"]) -> list[list[float]]: ...


class VoyageEmbedder:
    def __init__(
        self, api_key: str, model: str = "voyage-3.5", *, http: httpx.Client | None = None, timeout: float = 10.0
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._http = http or httpx.Client(timeout=timeout)

    def embed(self, texts: Sequence[str], input_type: Literal["query", "document"]) -> list[list[float]]:
        out: list[list[float]] = []
        for start in range(0, len(texts), 64):
            batch = list(texts[start : start + 64])
            resp = self._http.post(
                VOYAGE_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "input": batch,
                    "model": self._model,
                    "input_type": input_type,
                    "output_dimension": EMBEDDING_DIMS,
                },
            )
            resp.raise_for_status()
            data = sorted(resp.json()["data"], key=lambda d: d["index"])
            out.extend(d["embedding"] for d in data)
        return out
