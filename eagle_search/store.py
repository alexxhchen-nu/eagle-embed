"""Store: remembers one vector per image.

Interface
  known()                  -> {id: (sig, model, dim)}
  put(rows)                  insert or replace
  drop(ids)                  delete
  rename(pairs)              update display names, vectors untouched
  vectors(model, dim)      -> (ids, names, matrix)  matrix rows are unit vectors, same order as ids
  summary()                -> [(model, dim, count)]
  version()                  changes whenever the contents change, including from another process
"""
from __future__ import annotations

import sqlite3
from collections.abc import Hashable
from pathlib import Path
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from .types import Row


class Store(Protocol):
    def known(self) -> dict[str, tuple[str, str, int]]: ...
    def put(self, rows: list[Row]) -> None: ...
    def drop(self, ids: list[str]) -> None: ...
    def rename(self, pairs: list[tuple[str, str]]) -> None: ...
    def vectors(self, model: str, dim: int) -> tuple[list[str], list[str], NDArray[np.float32]]: ...
    def summary(self) -> list[tuple[str, int, int]]: ...
    def version(self) -> Hashable: ...


class SqliteStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        # serve calls the store from request threads, one at a time (it holds a lock around every call)
        self._c = sqlite3.connect(path, check_same_thread=False)
        self._c.execute("PRAGMA journal_mode=WAL")
        self._c.execute(
            """CREATE TABLE IF NOT EXISTS vec(
                 id TEXT PRIMARY KEY, name TEXT, ext TEXT, sig TEXT,
                 model TEXT, dim INTEGER, v BLOB NOT NULL)"""
        )
        self._writes = 0

    def known(self) -> dict[str, tuple[str, str, int]]:
        return {r[0]: (r[1], r[2], r[3]) for r in self._c.execute("SELECT id, sig, model, dim FROM vec")}

    def put(self, rows: list[Row]) -> None:
        self._c.executemany(
            "INSERT OR REPLACE INTO vec VALUES(?,?,?,?,?,?,?)",
            [(r.ref.id, r.ref.name, r.ref.ext, r.ref.sig, r.model, r.dim, r.vec.astype(np.float32).tobytes()) for r in rows],
        )
        self._commit()

    def drop(self, ids: list[str]) -> None:
        self._c.executemany("DELETE FROM vec WHERE id=?", [(i,) for i in ids])
        self._commit()

    def rename(self, pairs: list[tuple[str, str]]) -> None:
        changed = self._c.executemany("UPDATE vec SET name=? WHERE id=? AND name<>?", [(n, i, n) for i, n in pairs]).rowcount
        if changed:  # an unchanged library must not look like a change to a long-running searcher
            self._commit()
        else:
            self._c.rollback()

    def vectors(self, model: str, dim: int) -> tuple[list[str], list[str], NDArray[np.float32]]:
        rows = self._c.execute("SELECT id, name, v FROM vec WHERE model=? AND dim=?", (model, dim)).fetchall()
        ids = [r[0] for r in rows]
        names = [r[1] for r in rows]
        m = np.frombuffer(b"".join(r[2] for r in rows), dtype=np.float32).reshape(len(rows), dim)
        return ids, names, m

    def summary(self) -> list[tuple[str, int, int]]:
        return [tuple(r) for r in self._c.execute("SELECT model, dim, COUNT(*) FROM vec GROUP BY 1,2")]

    def version(self) -> Hashable:
        # data_version changes when ANOTHER connection commits; _writes covers this one
        return (self._c.execute("PRAGMA data_version").fetchone()[0], self._writes)

    def _commit(self) -> None:
        self._c.commit()
        self._writes += 1


class MemoryStore:
    """In-memory Store for tests."""

    def __init__(self) -> None:
        self._rows: dict[str, Row] = {}
        self._names: dict[str, str] = {}
        self._writes = 0

    def known(self) -> dict[str, tuple[str, str, int]]:
        return {i: (r.ref.sig, r.model, r.dim) for i, r in self._rows.items()}

    def put(self, rows: list[Row]) -> None:
        for r in rows:
            self._rows[r.ref.id] = r
            self._names[r.ref.id] = r.ref.name
        self._writes += 1

    def drop(self, ids: list[str]) -> None:
        for i in ids:
            self._rows.pop(i, None)
            self._names.pop(i, None)
        self._writes += 1

    def rename(self, pairs: list[tuple[str, str]]) -> None:
        for i, n in pairs:
            if i in self._names and self._names[i] != n:
                self._names[i] = n
                self._writes += 1

    def vectors(self, model: str, dim: int) -> tuple[list[str], list[str], NDArray[np.float32]]:
        keep = [i for i, r in self._rows.items() if r.model == model and r.dim == dim]
        m = np.stack([self._rows[i].vec for i in keep]) if keep else np.empty((0, dim), dtype=np.float32)
        return keep, [self._names[i] for i in keep], m

    def summary(self) -> list[tuple[str, int, int]]:
        counts: dict[tuple[str, int], int] = {}
        for r in self._rows.values():
            counts[(r.model, r.dim)] = counts.get((r.model, r.dim), 0) + 1
        return [(m, d, n) for (m, d), n in counts.items()]

    def version(self) -> Hashable:
        return self._writes
