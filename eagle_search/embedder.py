"""Embedder: turns images and query text into unit-length vectors in one shared space.

Interface
  name, dim                      identity of the vector space; a change means re-embed everything
  images(blobs: list[bytes])     -> list[Vector]   one vector per JPEG, same order
  query(text: str)               -> Vector
Errors: EmbedderError after its own retries, or when it is not configured.
Hidden: REST shape, backoff, the query prefix, renormalising.
"""
from __future__ import annotations

import base64
import os
import re
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .http import HttpError, request_json
from .types import EmbedderError, Vector

GEMINI = "https://generativelanguage.googleapis.com/v1beta"
SECRETS = Path.home() / ".config/mise/secrets.env"


class Embedder(Protocol):
    name: str
    dim: int

    def images(self, blobs: list[bytes]) -> list[Vector]: ...
    def query(self, text: str) -> Vector: ...


def _api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key and SECRETS.exists():
        m = re.search(r"^GEMINI_API_KEY=(.*)$", SECRETS.read_text(encoding="utf-8"), re.M)
        key = m.group(1).strip().strip("\"'") if m else ""
    if not key or "PASTE_YOUR_KEY" in key:
        raise EmbedderError(f"GEMINI_API_KEY missing: set it in {SECRETS}")
    return key


class GeminiEmbedder:
    name = "gemini-embedding-2"

    def __init__(self, dim: int = 1536):
        self.dim = dim

    def _embed(self, contents: list[dict[str, Any]]) -> list[Vector]:
        reqs = [
            {"model": f"models/{self.name}", "content": c, "output_dimensionality": self.dim}
            for c in contents
        ]
        try:
            out = request_json(
                f"{GEMINI}/models/{self.name}:batchEmbedContents",
                {"requests": reqs},
                {"x-goog-api-key": _api_key()},
            )
        except HttpError as e:
            raise EmbedderError(str(e)) from e
        embs = out.get("embeddings", [])
        if len(embs) != len(contents):
            raise EmbedderError(f"expected {len(contents)} embeddings, got {len(embs)}")
        vecs: list[Vector] = []
        for e in embs:
            v = np.asarray(e["values"], dtype=np.float32)
            n = np.linalg.norm(v)
            vecs.append(v / n if n else v)  # the API already normalises; this keeps it exact
        return vecs

    def images(self, blobs: list[bytes]) -> list[Vector]:
        # images get no task prefix: Google advises against prefixing multimodal input
        return self._embed(
            [{"parts": [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode()}}]} for b in blobs]
        )

    def query(self, text: str) -> Vector:
        return self._embed([{"parts": [{"text": f"task: search result | query: {text}"}]}])[0]
