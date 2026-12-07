"""check: the live self-test must pass for a sound embedder and fail loudly for each way one can be wrong."""
from __future__ import annotations

import numpy as np

from eagle_search.check import run_check
from tests.fakes import DIM, basis


class Stub:
    name = "stub"
    dim = DIM

    def __init__(self, red=None, blue=None, query=None):
        self._red = basis(0) if red is None else red
        self._blue = basis(1) if blue is None else blue
        self._query = basis(0) if query is None else query  # near the red image by default

    def images(self, blobs):
        assert len(blobs) == 2  # [red, blue]
        return [self._red, self._blue]

    def query(self, text):
        return self._query


def test_sound_embedder_passes():
    r = run_check(Stub())
    assert r.ok and not any(line.startswith("FAIL") for line in r.lines)


def test_text_closer_to_the_wrong_image_fails():
    r = run_check(Stub(query=basis(1)))
    assert not r.ok
    assert any(line.startswith("FAIL") and "text-to-image" in line for line in r.lines)


def test_wrong_dimension_fails():
    r = run_check(Stub(red=np.ones(DIM + 1, dtype=np.float32) / np.sqrt(DIM + 1)))
    assert not r.ok
    assert any(line.startswith("FAIL") and "red image" in line for line in r.lines)


def test_non_unit_vector_fails():
    r = run_check(Stub(blue=basis(1) * 3.0))
    assert not r.ok
    assert any(line.startswith("FAIL") and "blue image" in line for line in r.lines)
