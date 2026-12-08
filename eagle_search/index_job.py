"""IndexJob: the single background index run that `serve` starts on request (POST /index) and reports (GET /index/status).

Interface
  start(embedder) -> (started, status)   begin one run in a daemon thread; never starts a second one.
                                         started is False, and nothing is started, when a run already goes in this
                                         service (status["state"] == "running") or when another process holds the
                                         index lock (status["state"] == "busy"). Returns once the lock is taken or refused.
  status() -> dict                       a snapshot, safe to call from any thread at any time:
    {"state": "idle"|"running"|"done"|"failed"|"busy", "total", "todo", "embedded", "failed", "removed",
     "reason": None|"eagle"|"embedder"|"other", "error": None|str, "finished_at": None|epoch seconds}

The run builds its own store from `store_factory(db)` (a SQLite connection must not be shared with the request
threads), embeds with the embedder given to `start` (the service's current one), and takes the cross-process lock
without waiting (see lock.py), so it never overlaps the command line or the watcher. Failures are reported in the
status, never raised: LibraryUnavailable is reason "eagle", EmbedderError "embedder", anything else "other".
"done" and "failed" stay readable until the next run starts. "total" and "removed" are 0 until the run knows them
(total once Eagle has listed the library, removed when the run ends); "idle" means no run since the service started.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .embedder import Embedder
from .indexer import Indexer
from .library import Library
from .lock import IndexBusy, one_index_at_a_time
from .store import SqliteStore, Store
from .types import EmbedderError, ImageRef, LibraryUnavailable

Status = dict[str, Any]


def _status(state: str) -> Status:
    return {
        "state": state,
        "total": 0,
        "todo": 0,
        "embedded": 0,
        "failed": 0,
        "removed": 0,
        "reason": None,
        "error": None,
        "finished_at": None,
    }


class _Attempt:
    """What one call of `start` waits for: the status as it was once the lock was taken or refused."""

    def __init__(self) -> None:
        self.ready = threading.Event()
        self.status: Status | None = None


class _Sized:
    """The library, reporting how many images it listed."""

    def __init__(self, library: Library, on_total: Callable[[int], None]):
        self._lib, self._on_total = library, on_total

    def images(self) -> list[ImageRef]:
        images = self._lib.images()
        self._on_total(len(images))
        return images

    def thumbnail(self, id: str) -> bytes:
        return self._lib.thumbnail(id)

    def available(self) -> bool:
        return self._lib.available()


class IndexJob:
    def __init__(self, library: Library, db: Path, store_factory: Callable[[Path], Store] = SqliteStore):
        self._lib, self._db, self._make_store = library, db, store_factory
        self._mu = threading.Lock()  # guards _st only; held for a dict update, never across I/O
        self._st = _status("idle")

    def status(self) -> Status:
        with self._mu:
            return dict(self._st)

    def start(self, embedder: Embedder) -> tuple[bool, Status]:
        with self._mu:
            if self._st["state"] == "running":
                return False, dict(self._st)
            self._st = _status("running")
        attempt = _Attempt()
        threading.Thread(target=self._run, args=(embedder, attempt), daemon=True, name="index-job").start()
        attempt.ready.wait()
        assert attempt.status is not None
        return attempt.status["state"] != "busy", attempt.status

    # ---------------------------------------------------------------- the thread

    def _update(self, **fields: Any) -> None:
        with self._mu:
            self._st.update(fields)

    def _publish(self, attempt: _Attempt) -> None:
        if attempt.status is None:
            attempt.status = self.status()
        attempt.ready.set()

    def _end(self, state: str, reason: str | None = None, error: str | None = None) -> None:
        self._update(state=state, reason=reason, error=error, finished_at=time.time())

    def _run(self, embedder: Embedder, attempt: _Attempt) -> None:
        try:
            with one_index_at_a_time(self._db, wait=0):
                self._publish(attempt)  # the caller of start() may answer now: the run is ours
                store = self._make_store(self._db)
                report = Indexer(_Sized(self._lib, lambda n: self._update(total=n)), embedder, store).sync(
                    warn=lambda _s: self._bump_failed(),
                    progress=lambda done, todo: self._update(embedded=done, todo=todo),
                )
            self._update(total=report.total, embedded=report.embedded, failed=report.failed, removed=report.removed)
            self._end("done")
        except IndexBusy:
            self._end("busy", error="another process is indexing")
        except LibraryUnavailable as e:
            self._end("failed", "eagle", str(e) or type(e).__name__)
        except EmbedderError as e:
            self._end("failed", "embedder", str(e) or type(e).__name__)
        except Exception as e:  # the thread boundary: whatever went wrong is reported, and must not take the service down
            self._end("failed", "other", f"{type(e).__name__}: {e}")
        finally:
            self._publish(attempt)

    def _bump_failed(self) -> None:
        with self._mu:
            self._st["failed"] += 1
