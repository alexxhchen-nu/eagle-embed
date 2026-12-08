"""Two doorbells (the watcher, a wake-up catch-up, you by hand) can ring at once; indexing must not overlap."""
from pathlib import Path

import pytest

from eagle_search.lock import IndexBusy, one_index_at_a_time


def test_second_run_waits_then_gives_up_while_the_first_holds_the_lock(tmp_path: Path):
    db = tmp_path / "embeddings.db"
    with (
        one_index_at_a_time(db),
        pytest.raises(SystemExit, match="gave up waiting"),
        one_index_at_a_time(db, wait=0.2),
    ):
        pytest.fail("two index runs overlapped")


def test_lock_is_free_again_after_the_first_run_ends(tmp_path: Path):
    db = tmp_path / "embeddings.db"
    with one_index_at_a_time(db):
        pass
    with one_index_at_a_time(db, wait=0.2):
        pass


def test_lock_is_released_when_the_first_run_crashes(tmp_path: Path):
    db = tmp_path / "embeddings.db"
    with pytest.raises(RuntimeError), one_index_at_a_time(db):
        raise RuntimeError("embedder blew up")
    with one_index_at_a_time(db, wait=0.2):
        pass


def test_wait_zero_raises_index_busy_at_once_instead_of_exiting(tmp_path: Path):
    db = tmp_path / "embeddings.db"
    with one_index_at_a_time(db):
        with pytest.raises(IndexBusy), one_index_at_a_time(db, wait=0):
            pytest.fail("two index runs overlapped")
    with one_index_at_a_time(db, wait=0):  # and the lock is taken normally once it is free
        pass
