import gc

import numpy as np
import pytest

from eagle_search.store import MemoryStore, SqliteStore
from eagle_search.types import ImageRef, Row
from tests.fakes import basis, unit

M, D = "model-a", 8


def row(id, name=None, sig=None, vec=None, model=M, dim=D):
    ref = ImageRef(id, name or f"name-{id}", "png", sig or f"sig-{id}")
    return Row(ref, model, dim, basis(0, dim) if vec is None else vec)


def by_id(store, model=M, dim=D):
    ids, names, m = store.vectors(model, dim)
    return {i: (n, m[k]) for k, (i, n) in enumerate(zip(ids, names))}


@pytest.fixture(params=["memory", "sqlite"])
def any_store(request, tmp_path):
    return MemoryStore() if request.param == "memory" else SqliteStore(tmp_path / "v.db")


def test_empty_store(any_store):
    assert any_store.known() == {}
    assert any_store.summary() == []
    ids, names, m = any_store.vectors(M, D)
    assert (ids, names) == ([], []) and m.shape == (0, D)


def test_put_then_known_and_vectors_round_trip(any_store):
    v = unit(1, 2, 3)
    any_store.put([row("a", "Alpha", "s1", v), row("b", "Beta", "s2", basis(1))])
    assert any_store.known() == {"a": ("s1", M, D), "b": ("s2", M, D)}
    got = by_id(any_store)
    assert got["a"][0] == "Alpha"
    assert (got["a"][1] == v).all()
    assert got["b"][0] == "Beta"


def test_put_of_an_existing_id_replaces_it(any_store):
    any_store.put([row("a", "Old", "s1", basis(0))])
    any_store.put([row("a", "New", "s2", basis(1))])
    assert any_store.known() == {"a": ("s2", M, D)}
    got = by_id(any_store)
    assert list(got) == ["a"]
    assert got["a"][0] == "New"
    assert (got["a"][1] == basis(1)).all()
    assert any_store.summary() == [(M, D, 1)]


def test_put_of_an_existing_id_under_a_new_model_moves_it(any_store):
    any_store.put([row("a", model="m1")])
    any_store.put([row("a", model="m2", dim=4, vec=basis(0, 4))])
    assert any_store.known() == {"a": ("sig-a", "m2", 4)}
    assert any_store.summary() == [("m2", 4, 1)]


def test_drop_removes_only_the_given_ids(any_store):
    any_store.put([row("a"), row("b"), row("c")])
    any_store.drop(["a", "c"])
    assert set(any_store.known()) == {"b"}
    assert list(by_id(any_store)) == ["b"]


def test_rename_changes_the_name_and_leaves_everything_else(any_store):
    v = unit(3, 1, 4)
    any_store.put([row("a", "Old", "s1", v), row("b", "Other")])
    any_store.rename([("a", "Fresh")])
    assert any_store.known()["a"] == ("s1", M, D)
    got = by_id(any_store)
    assert got["a"][0] == "Fresh"
    assert (got["a"][1] == v).all()
    assert got["b"][0] == "Other"


def test_rename_of_an_id_that_is_not_stored_stores_nothing(any_store):
    any_store.put([row("a")])
    any_store.rename([("ghost", "Boo"), ("a", "name-a")])
    assert set(any_store.known()) == {"a"}
    assert list(by_id(any_store)) == ["a"]


def test_vectors_filters_by_model_and_dim(any_store):
    any_store.put(
        [
            row("a1", vec=basis(0)),
            row("a2", vec=basis(1)),
            row("small", dim=4, vec=basis(0, 4)),
            row("other", model="model-b", vec=basis(2)),
        ]
    )
    assert set(by_id(any_store, M, D)) == {"a1", "a2"}
    assert set(by_id(any_store, M, 4)) == {"small"}
    assert set(by_id(any_store, "model-b", D)) == {"other"}
    assert by_id(any_store, "model-c", D) == {}


def test_vectors_rows_are_unit_float32_aligned_with_ids_and_names(any_store):
    vecs = {f"id{i}": unit(1, i, 2 * i + 1) for i in range(5)}
    any_store.put([row(i, f"Name {i}", vec=v) for i, v in vecs.items()])
    ids, names, m = any_store.vectors(M, D)
    assert m.dtype == np.float32 and m.shape == (5, D)
    assert np.linalg.norm(m, axis=1) == pytest.approx(1.0, abs=1e-6)
    for k, i in enumerate(ids):
        assert names[k] == f"Name {i}"
        assert (m[k] == vecs[i]).all()


def test_summary_counts_per_model_and_dim(any_store):
    any_store.put(
        [
            row("a"),
            row("b"),
            row("c", model="m2"),
            row("d", dim=4, vec=basis(0, 4)),
            row("e", dim=4, vec=basis(0, 4)),
            row("f", dim=4, vec=basis(0, 4)),
        ]
    )
    assert sorted(any_store.summary()) == sorted([(M, 4, 3), (M, D, 2), ("m2", D, 1)])


def test_summary_follows_drops(any_store):
    any_store.put([row("a"), row("b")])
    any_store.drop(["a", "b"])
    assert any_store.summary() == []


def test_version_changes_after_every_mutating_call(any_store):
    seen = [any_store.version()]
    any_store.put([row("a", "Old"), row("b")])
    seen.append(any_store.version())
    any_store.rename([("a", "New")])
    seen.append(any_store.version())
    any_store.drop(["b"])
    seen.append(any_store.version())
    any_store.put([row("a", "New", sig="s2")])
    seen.append(any_store.version())
    assert len(set(seen)) == len(seen)


def test_version_is_stable_while_nothing_is_written(any_store):
    any_store.put([row("a")])
    v = any_store.version()
    any_store.known(), any_store.vectors(M, D), any_store.summary()
    assert any_store.version() == v


def test_version_is_usable_as_a_cache_key(any_store):
    cache = {any_store.version(): "old"}
    any_store.put([row("a")])
    assert any_store.version() not in cache


# --- SqliteStore only: several processes share one file ---------------------------------


@pytest.fixture
def db(tmp_path):
    return tmp_path / "v.db"


def test_sqlite_second_store_on_the_same_file_sees_committed_writes(db):
    writer, reader = SqliteStore(db), SqliteStore(db)
    writer.put([row("a", "Alpha", vec=unit(1, 1))])
    assert reader.known() == {"a": ("sig-a", M, D)}
    assert by_id(reader)["a"][0] == "Alpha"
    writer.rename([("a", "Renamed")])
    writer.put([row("b")])
    writer.drop(["a"])
    assert set(reader.known()) == {"b"}


def test_sqlite_version_changes_when_another_store_writes(db):
    writer, reader = SqliteStore(db), SqliteStore(db)
    writer.put([row("a")])
    before = reader.version()
    assert reader.version() == before
    writer.put([row("b")])
    after_put = reader.version()
    assert after_put != before
    writer.rename([("b", "Changed")])
    after_rename = reader.version()
    assert after_rename != after_put
    writer.drop(["a"])
    assert reader.version() != after_rename


def test_sqlite_data_survives_closing_and_reopening(db):
    first = SqliteStore(db)
    v = unit(2, 7, 1)
    first.put([row("a", "Alpha", "s1", v), row("b", "Beta", model="m2")])
    first.rename([("b", "Bravo")])
    del first
    gc.collect()
    again = SqliteStore(db)
    assert again.known() == {"a": ("s1", M, D), "b": ("sig-b", "m2", D)}
    assert (by_id(again)["a"][1] == v).all()
    assert by_id(again, "m2")["b"][0] == "Bravo"


def test_sqlite_creates_missing_parent_directories(tmp_path):
    s = SqliteStore(tmp_path / "deep" / "er" / "v.db")
    s.put([row("a")])
    assert set(s.known()) == {"a"}
