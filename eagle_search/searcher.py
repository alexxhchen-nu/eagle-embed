"""Searcher: finds the stored images closest to a sentence or to another image.

Interface
  text(q, k)         -> list[Hit]   best first
  similar(id, k)     -> list[Hit]   best first, the item itself excluded
  resolve(ref)       -> (id, name)  `ref` is an item id or a fragment of exactly one name
Errors: IndexEmpty, UnknownItem, Ambiguous(names); EmbedderError from `text`.
A search made after another process finished indexing sees the new vectors without a restart.
Hidden: one matrix-vector product, and a cache of the matrix keyed on Store.version().
"""
from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from .embedder import Embedder
from .store import Store
from .types import Ambiguous, Hit, IndexEmpty, UnknownItem


class Searcher:
    def __init__(self, embedder: Embedder, store: Store):
        self._emb, self._store = embedder, store
        self._version: object = object()
        self._ids: list[str] = []
        self._names: list[str] = []
        self._m: NDArray[np.float32] = np.empty((0, embedder.dim), dtype=np.float32)

    def _load(self) -> None:
        v = self._store.version()
        if v != self._version:
            self._ids, self._names, self._m = self._store.vectors(self._emb.name, self._emb.dim)
            self._version = v
        if not self._ids:
            held = ", ".join(f"{m} @ {d} ({n})" for m, d, n in self._store.summary()) or "nothing"
            raise IndexEmpty(
                f"no vectors for {self._emb.name} @ {self._emb.dim}; the store holds {held}. "
                "Run `index` to build this space (it embeds every image again)"
            )

    def _top(self, scores: NDArray[np.float32], k: int, skip: int | None = None) -> list[Hit]:
        out: list[Hit] = []
        for j in np.argsort(-scores):
            if j == skip:
                continue
            out.append(Hit(self._ids[j], self._names[j], float(scores[j])))
            if len(out) == k:
                break
        return out

    def text(self, q: str, k: int = 20) -> list[Hit]:
        self._load()
        return self._top(self._m @ self._emb.query(q), k)

    def resolve(self, ref: str) -> tuple[str, str]:
        self._load()
        if ref in self._ids:
            i = self._ids.index(ref)
            return self._ids[i], self._names[i]
        hits = [j for j, n in enumerate(self._names) if ref.lower() in n.lower()]
        if not hits:
            raise UnknownItem(f"no item matches {ref!r}")
        if len(hits) > 1:
            raise Ambiguous(ref, [self._names[j] for j in hits])
        return self._ids[hits[0]], self._names[hits[0]]

    def similar(self, id: str, k: int = 20) -> list[Hit]:
        self._load()
        if id not in self._ids:
            raise UnknownItem(f"no stored item with id {id!r}")
        i = self._ids.index(id)
        return self._top(self._m @ self._m[i], k, skip=i)
