"""Indexer: keeps the Store in step with the Library.

Interface
  sync(limit=None, log=None, warn=None, progress=None) -> Report
    Idempotent. Embeds only images that are new or whose content signature, model or dimension
    changed; drops images that left the library; refreshes display names without re-embedding.
    Commits after every batch, so an interrupted run loses at most one batch.
    Callers must not run two syncs against one Store at the same time.
    progress(done, todo), when given, is called once right after the work is known (done=0, todo = images
    that will be embedded, after `limit`) and after every committed batch (done = vectors stored so far in
    this run). Images that cannot be read are never counted in `done`, so done may end below todo.
Errors: LibraryUnavailable / EmbedderError propagate; vectors already stored are kept.
"""
from __future__ import annotations

from collections.abc import Callable

from .embedder import Embedder
from .library import Library
from .store import Store
from .types import ImageRef, Report, Row

BATCH = 16


class Indexer:
    def __init__(self, library: Library, embedder: Embedder, store: Store, batch: int = BATCH):
        self._lib, self._emb, self._store, self._batch = library, embedder, store, batch

    def sync(
        self,
        limit: int | None = None,
        log: Callable[[str], None] | None = None,
        warn: Callable[[str], None] | None = None,
        progress: Callable[[int, int], None] | None = None,
    ) -> Report:
        log = log or (lambda _s: None)
        warn = warn or (lambda _s: None)
        images = self._lib.images()
        self._store.rename([(i.id, i.name) for i in images])
        known = self._store.known()
        want = (self._emb.name, self._emb.dim)
        todo = [i for i in images if known.get(i.id) != (i.sig, *want)]
        gone = sorted(set(known) - {i.id for i in images})
        if gone:
            self._store.drop(gone)
        report = Report(total=len(images), skipped=len(images) - len(todo), removed=len(gone))
        log(f"{len(images)} images, {len(todo)} to embed, {len(gone)} removed")
        if limit:
            todo = todo[:limit]
        if progress:
            progress(0, len(todo))
        for s in range(0, len(todo), self._batch):
            refs: list[ImageRef] = []
            blobs: list[bytes] = []
            for ref in todo[s : s + self._batch]:
                try:
                    blobs.append(self._lib.thumbnail(ref.id))
                    refs.append(ref)
                except Exception as e:  # one unreadable image must not stop the run
                    report.failed += 1
                    warn(f"  skip {ref.id} {ref.name}: {e}")
            if not refs:
                continue
            vecs = self._emb.images(blobs)
            self._store.put([Row(r, want[0], want[1], v) for r, v in zip(refs, vecs)])
            report.embedded += len(refs)
            log(f"  {report.embedded}/{len(todo)}")
            if progress:
                progress(report.embedded, len(todo))
        log("done")
        return report
