"""Embedder: turns images and query text into unit-length vectors in one shared space.

Interface
  name, dim                      identity of the vector space; a change means re-embed everything
  images(blobs: list[bytes])     -> list[Vector]   one vector per JPEG, same order
  query(text: str)               -> Vector
Errors: EmbedderError after its own retries, or when the API key is not configured.
Hidden: REST shapes, backoff, query prefixes and task fields, renormalising, key lookup.

Adapters, chosen by `config.EmbedSettings.provider` through `make_embedder`:
  gemini  built and run live (gemini-embedding-2)
  jina    built from Jina's published request schema; NOT run live yet (needs JINA_API_KEY).
          Run `eagle_embed.py check` after configuring it: it embeds a text and two images and reports the result.
"""
from __future__ import annotations

import base64
from typing import Any, Protocol

import numpy as np

from .config import SECRETS, EmbedSettings, read_secret
from .http import HttpError, request_json
from .types import EmbedderError, Vector


class Embedder(Protocol):
    name: str
    dim: int

    def images(self, blobs: list[bytes]) -> list[Vector]: ...
    def query(self, text: str) -> Vector: ...


def _unit(values: Any) -> Vector:
    v = np.asarray(values, dtype=np.float32)
    n = float(np.linalg.norm(v))
    return v / n if n else v  # providers normalise already; this makes it exact


def _key(cfg: EmbedSettings) -> str:
    key = read_secret(cfg.api_key_env)
    if not key:
        raise EmbedderError(f"{cfg.api_key_env} is missing: set it in the environment or in {SECRETS}")
    return key


class GeminiEmbedder:
    def __init__(self, cfg: EmbedSettings):
        self._cfg = cfg
        self.name = cfg.model
        self.dim = cfg.dim

    def _embed(self, contents: list[dict[str, Any]]) -> list[Vector]:
        reqs = [
            {"model": f"models/{self.name}", "content": c, "output_dimensionality": self.dim}
            for c in contents
        ]
        try:
            out = request_json(
                f"{self._cfg.base_url}/models/{self.name}:batchEmbedContents",
                {"requests": reqs},
                {"x-goog-api-key": _key(self._cfg)},
            )
        except HttpError as e:
            raise EmbedderError(str(e)) from e
        embs = out.get("embeddings", [])
        if len(embs) != len(contents):
            raise EmbedderError(f"expected {len(contents)} embeddings, got {len(embs)}")
        return [_unit(e["values"]) for e in embs]

    def images(self, blobs: list[bytes]) -> list[Vector]:
        # images get no task prefix: Google advises against prefixing multimodal input
        return self._embed(
            [{"parts": [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode()}}]} for b in blobs]
        )

    def query(self, text: str) -> Vector:
        return self._embed([{"parts": [{"text": f"task: search result | query: {text}"}]}])[0]


class JinaEmbedder:
    """POST {base_url}/embeddings. `model` selects the request shape; images go in as {"image": <base64>}."""

    def __init__(self, cfg: EmbedSettings):
        self._cfg = cfg
        self.name = cfg.model
        self.dim = cfg.dim

    def _task(self, kind: str) -> str | None:
        if self.name == "jina-clip-v2":  # docs: set retrieval.query for queries, leave unset for documents
            return "retrieval.query" if kind == "query" else None
        return "retrieval.query" if kind == "query" else "retrieval.passage"

    def _embed(self, items: list[dict[str, str]], kind: str) -> list[Vector]:
        body: dict[str, Any] = {
            "model": self.name,
            "input": items,
            "dimensions": self.dim,
            "embedding_type": "float",
        }
        task = self._task(kind)
        if task:
            body["task"] = task
        try:
            out = request_json(
                f"{self._cfg.base_url}/embeddings",
                body,
                {"Authorization": f"Bearer {_key(self._cfg)}"},
            )
        except HttpError as e:
            raise EmbedderError(str(e)) from e
        data = out.get("data")
        if not isinstance(data, list) or len(data) != len(items) or any("embedding" not in d for d in data):
            raise EmbedderError(f"unexpected Jina response: expected {len(items)} items with 'embedding'")
        data = sorted(data, key=lambda d: d.get("index", 0))
        return [_unit(d["embedding"]) for d in data]

    def images(self, blobs: list[bytes]) -> list[Vector]:
        return self._embed([{"image": base64.b64encode(b).decode()} for b in blobs], "document")

    def query(self, text: str) -> Vector:
        return self._embed([{"text": text}], "query")[0]


def make_embedder(cfg: EmbedSettings) -> Embedder:
    if cfg.provider == "gemini":
        return GeminiEmbedder(cfg)
    if cfg.provider == "jina":
        return JinaEmbedder(cfg)
    raise EmbedderError(f"unknown provider {cfg.provider!r}")
