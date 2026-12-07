"""Value types and errors shared by every module. No behaviour lives here."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Vector = NDArray[np.float32]


@dataclass(frozen=True)
class ImageRef:
    """An image in the library. `sig` identifies its content (size and dimensions), not its metadata."""

    id: str
    name: str
    ext: str
    sig: str


@dataclass(frozen=True)
class Hit:
    id: str
    name: str
    score: float  # cosine similarity, [-1, 1]


@dataclass
class Report:
    total: int = 0  # images in the library
    embedded: int = 0
    skipped: int = 0  # already stored and unchanged
    removed: int = 0  # stored but no longer in the library
    failed: int = 0  # could not be read


@dataclass(frozen=True)
class Row:
    """One stored fingerprint."""

    ref: ImageRef
    model: str
    dim: int
    vec: Vector


class LibraryUnavailable(Exception):
    """The image source cannot be read (for Eagle: it is closed or unreachable)."""


class EmbedderError(Exception):
    """The embedding service failed after its own retries, or is not configured."""


class IndexEmpty(Exception):
    """Nothing has been indexed yet for the current model and dimension."""


class UnknownItem(Exception):
    """No stored item matches the reference."""


class Ambiguous(Exception):
    """A name fragment matches several items; `names` lists them."""

    def __init__(self, ref: str, names: list[str]):
        super().__init__(f"{len(names)} items match {ref!r}")
        self.names = names
