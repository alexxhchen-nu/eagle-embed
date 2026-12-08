import pytest

from eagle_search.indexer import Indexer
from eagle_search.types import EmbedderError
from tests.fakes import FakeEmbedder, FakeLibrary, refs, unit


def make(store, embedder, n=5, batch=16):
    lib = FakeLibrary(refs(n))
    return lib, Indexer(lib, embedder, store, batch=batch)


def vectors_by_id(store, embedder):
    ids, names, m = store.vectors(embedder.name, embedder.dim)
    return {i: (n, m[k].copy()) for k, (i, n) in enumerate(zip(ids, names))}


def test_first_sync_embeds_everything(store, embedder):
    lib, ix = make(store, embedder, n=5)
    r = ix.sync()
    assert (r.total, r.embedded, r.skipped, r.removed, r.failed) == (5, 5, 0, 0, 0)
    assert set(store.known()) == {f"id{i}" for i in range(5)}


def test_second_sync_with_nothing_changed_embeds_nothing(store, embedder):
    lib, ix = make(store, embedder, n=5)
    ix.sync()
    embedder.reset_counts()
    r = ix.sync()
    assert r.embedded == 0
    assert r.skipped == r.total == 5
    assert (r.removed, r.failed) == (0, 0)
    assert embedder.total_embedded == 0


def test_changed_signature_reembeds_only_that_image(store, embedder):
    lib, ix = make(store, embedder, n=5)
    ix.sync()
    embedder.reset_counts()
    lib.resign("id2", "sig-new")
    r = ix.sync()
    assert (r.embedded, r.skipped) == (1, 4)
    assert embedder.embedded == [FakeLibrary.blob_of("id2")]
    assert store.known()["id2"][0] == "sig-new"


def test_renamed_image_is_not_reembedded_but_its_name_is_updated(store, embedder):
    lib, ix = make(store, embedder, n=3)
    ix.sync()
    before = vectors_by_id(store, embedder)["id1"][1]
    embedder.reset_counts()
    lib.rename("id1", "a better name")
    r = ix.sync()
    assert (r.embedded, r.skipped) == (0, 3)
    assert embedder.total_embedded == 0
    name, vec = vectors_by_id(store, embedder)["id1"]
    assert name == "a better name"
    assert (vec == before).all()


def test_images_that_left_the_library_are_dropped(store, embedder):
    lib, ix = make(store, embedder, n=5)
    ix.sync()
    lib.remove("id0", "id3")
    r = ix.sync()
    assert (r.total, r.removed, r.embedded, r.skipped) == (3, 2, 0, 3)
    assert set(store.known()) == {"id1", "id2", "id4"}


def test_unreadable_image_is_counted_warned_and_the_rest_of_the_batch_is_stored(store, embedder):
    lib, ix = make(store, embedder, n=5)
    lib.broken.add("id2")
    warnings: list[str] = []
    r = ix.sync(warn=warnings.append)
    assert (r.embedded, r.failed) == (4, 1)
    assert len(warnings) == 1 and "id2" in warnings[0]
    assert set(store.known()) == {"id0", "id1", "id3", "id4"}
    assert embedder.image_calls == [4]


def test_unreadable_image_is_retried_by_the_next_sync(store, embedder):
    lib, ix = make(store, embedder, n=3)
    lib.broken.add("id1")
    ix.sync()
    lib.broken.clear()
    r = ix.sync()
    assert (r.embedded, r.skipped, r.failed) == (1, 2, 0)
    assert "id1" in store.known()


def test_batch_with_only_unreadable_images_does_not_call_the_embedder(store, embedder):
    lib, ix = make(store, embedder, n=4, batch=2)
    lib.broken.update({"id0", "id1"})
    r = ix.sync()
    assert (r.embedded, r.failed) == (2, 2)
    assert embedder.image_calls == [2]


def test_limit_caps_the_number_embedded(store, embedder):
    lib, ix = make(store, embedder, n=10)
    r = ix.sync(limit=3)
    assert r.embedded == 3
    assert len(store.known()) == 3
    assert embedder.total_embedded == 3


def test_limited_sync_is_finished_by_the_next_one(store, embedder):
    lib, ix = make(store, embedder, n=10)
    ix.sync(limit=3)
    r = ix.sync()
    assert (r.embedded, r.skipped) == (7, 3)
    assert len(store.known()) == 10


@pytest.mark.parametrize("change", [{"name": "other-model"}, {"dim": 4}], ids=["different name", "different dim"])
def test_different_embedder_identity_makes_every_image_new(store, embedder, change):
    other = FakeEmbedder(**change)
    lib = FakeLibrary(refs(4))
    Indexer(lib, embedder, store).sync()
    r = Indexer(lib, other, store).sync()
    assert (r.embedded, r.skipped) == (4, 0)
    assert other.total_embedded == 4
    # the old vectors are replaced, not kept beside the new ones
    assert store.summary() == [(other.name, other.dim, 4)]


@pytest.mark.parametrize("batch, n, expected", [(4, 10, [4, 4, 2]), (1, 3, [1, 1, 1]), (16, 40, [16, 16, 8]), (5, 5, [5])])
def test_embedder_never_gets_more_than_batch_images(store, embedder, batch, n, expected):
    lib, ix = make(store, embedder, n=n, batch=batch)
    ix.sync()
    assert embedder.image_calls == expected


def test_batches_stay_within_the_limit_when_some_images_fail(store, embedder):
    lib, ix = make(store, embedder, n=9, batch=4)
    lib.broken.update({"id1", "id5"})
    r = ix.sync()
    assert r.embedded == 7 and r.failed == 2
    assert embedder.image_calls and max(embedder.image_calls) <= 4
    assert sum(embedder.image_calls) == 7


def test_vectors_stored_before_an_embedder_error_are_kept(store, embedder):
    lib, ix = make(store, embedder, n=10, batch=4)
    embedder.fail_on_call = 2
    with pytest.raises(EmbedderError):
        ix.sync()
    assert set(store.known()) == {f"id{i}" for i in range(4)}
    # and a later healthy run only does the rest
    embedder.fail_on_call = None
    embedder.reset_counts()
    r = ix.sync()
    assert (r.embedded, r.skipped) == (6, 4)
    assert len(store.known()) == 10


def test_stored_vector_is_the_one_the_embedder_returned(store, embedder):
    lib, ix = make(store, embedder, n=2)
    embedder.near(FakeLibrary.blob_of("id1"), unit(0, 1))
    ix.sync()
    name, vec = vectors_by_id(store, embedder)["id1"]
    assert name == "name-id1"
    assert vec == pytest.approx(unit(0, 1))


def test_progress_is_reported_once_the_work_is_known_and_after_every_committed_batch(store, embedder):
    lib, ix = make(store, embedder, n=10, batch=4)
    calls: list[tuple[int, int]] = []
    ix.sync(progress=lambda done, todo: calls.append((done, todo)))
    assert calls == [(0, 10), (4, 10), (8, 10), (10, 10)]


def test_progress_counts_only_stored_vectors_and_the_todo_after_limit(store, embedder):
    lib, ix = make(store, embedder, n=6, batch=2)
    lib.broken.update({"id0", "id1"})  # the whole first batch is unreadable: nothing is committed for it
    calls: list[tuple[int, int]] = []
    ix.sync(limit=4, progress=lambda done, todo: calls.append((done, todo)))
    assert calls == [(0, 4), (2, 4)]


def test_progress_is_called_once_even_when_there_is_nothing_to_embed(store, embedder):
    lib, ix = make(store, embedder, n=3)
    ix.sync()
    calls: list[tuple[int, int]] = []
    ix.sync(progress=lambda done, todo: calls.append((done, todo)))
    assert calls == [(0, 0)]
