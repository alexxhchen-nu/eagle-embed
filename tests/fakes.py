"""Test doubles for the Library and Embedder seams, plus small vector helpers."""
from __future__ import annotations

from dataclasses import replace
import hashlib

import numpy as np

from eagle_search.types import EmbedderError, ImageRef, Vector

DIM = 8


def unit(*components: float, dim: int = DIM) -> Vector:
    """A unit-length float32 vector whose first coordinates are `components` (rest zero)."""
    v = np.zeros(dim, dtype=np.float32)
    v[: len(components)] = components
    return v / np.linalg.norm(v)


def basis(i: int, dim: int = DIM) -> Vector:
    v = np.zeros(dim, dtype=np.float32)
    v[i] = 1.0
    return v


def _hashed(data: bytes, dim: int) -> Vector:
    seed = int.from_bytes(hashlib.sha256(data).digest()[:8], "little")
    v = np.random.default_rng(seed).normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def refs(n: int, prefix: str = "id") -> list[ImageRef]:
    return [ImageRef(f"{prefix}{i}", f"name-{prefix}{i}", "png", f"sig-{prefix}{i}") for i in range(n)]


class FakeLibrary:
    """In-memory Library. Tests mutate `items`, `blobs` and `broken` between syncs."""

    def __init__(self, items: list[ImageRef] | None = None):
        self.items: list[ImageRef] = list(items or [])
        self.blobs: dict[str, bytes] = {}
        self.broken: set[str] = set()  # ids whose thumbnail raises

    @staticmethod
    def blob_of(id: str) -> bytes:
        return f"jpeg:{id}".encode()

    def images(self) -> list[ImageRef]:
        return list(self.items)

    def thumbnail(self, id: str) -> bytes:
        if id in self.broken:
            raise OSError(f"cannot read {id}")
        return self.blobs.get(id, self.blob_of(id))

    def available(self) -> bool:
        return True

    # mutation helpers --------------------------------------------------
    def _replace(self, id: str, **changes: str) -> None:
        self.items = [replace(r, **changes) if r.id == id else r for r in self.items]

    def add(self, ref: ImageRef) -> None:
        self.items.append(ref)

    def remove(self, *ids: str) -> None:
        self.items = [r for r in self.items if r.id not in ids]

    def rename(self, id: str, name: str) -> None:
        self._replace(id, name=name)

    def resign(self, id: str, sig: str) -> None:
        self._replace(id, sig=sig)


class FakeEmbedder:
    """Deterministic Embedder. Content decides the vector, so tests decide who is near whom.

    `image_vectors` maps thumbnail bytes to a vector, `query_vectors` maps query text to one;
    anything not listed gets a stable pseudo-random unit vector. Calls are recorded.
    """

    def __init__(self, name: str = "fake-embed", dim: int = DIM):
        self.name = name
        self.dim = dim
        self.image_vectors: dict[bytes, Vector] = {}
        self.query_vectors: dict[str, Vector] = {}
        self.image_calls: list[int] = []  # size of every images() call, in order
        self.embedded: list[bytes] = []  # every blob embedded, in order
        self.query_calls: list[str] = []
        self.fail_on_call: int | None = None  # 1-based images() call that raises EmbedderError

    @property
    def total_embedded(self) -> int:
        return len(self.embedded)

    def near(self, blob: bytes, vec: Vector) -> None:
        self.image_vectors[blob] = vec

    def answer(self, text: str, vec: Vector) -> None:
        self.query_vectors[text] = vec

    def images(self, blobs: list[bytes]) -> list[Vector]:
        self.image_calls.append(len(blobs))
        if self.fail_on_call == len(self.image_calls):
            raise EmbedderError("injected failure")
        self.embedded.extend(blobs)
        return [self.image_vectors.get(b, _hashed(b, self.dim)) for b in blobs]

    def query(self, text: str) -> Vector:
        self.query_calls.append(text)
        return self.query_vectors.get(text, _hashed(text.encode(), self.dim))

    def reset_counts(self) -> None:
        self.image_calls.clear()
        self.embedded.clear()
        self.query_calls.clear()
