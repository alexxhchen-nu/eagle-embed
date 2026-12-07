import pytest

from eagle_search.indexer import Indexer
from eagle_search.searcher import Searcher
from eagle_search.types import Ambiguous, ImageRef, IndexEmpty, Row, UnknownItem
from tests.fakes import FakeLibrary, basis, refs, unit


def fill(store, embedder, items):
    """items: [(id, name, vector)] stored under the embedder's identity."""
    store.put([Row(ImageRef(i, n, "png", f"sig-{i}"), embedder.name, embedder.dim, v) for i, n, v in items])


@pytest.fixture
def ranked(store, embedder):
    """Four images at known angles from basis(0); stored worst-first so order must come from scores."""
    fill(
        store,
        embedder,
        [
            ("opposite", "Opposite", -basis(0)),
            ("orthogonal", "Orthogonal", basis(1)),
            ("diagonal", "Diagonal", unit(1, 1)),
            ("exact", "Exact", basis(0)),
        ],
    )
    embedder.answer("q", basis(0))
    return Searcher(embedder, store)


def test_text_returns_hits_best_first_with_cosine_scores(ranked):
    hits = ranked.text("q", k=10)
    assert [h.id for h in hits] == ["exact", "diagonal", "orthogonal", "opposite"]
    assert [h.score for h in hits] == pytest.approx([1.0, 2**-0.5, 0.0, -1.0], abs=1e-6)
    assert hits[0].name == "Exact"


def test_text_honours_k(ranked):
    assert [h.id for h in ranked.text("q", k=2)] == ["exact", "diagonal"]
    assert len(ranked.text("q", k=1)) == 1


def test_text_with_k_above_the_item_count_returns_every_item(ranked):
    assert len(ranked.text("q", k=100)) == 4


def test_similar_excludes_the_item_itself_and_ranks_the_rest(ranked):
    hits = ranked.similar("exact", k=10)
    assert [h.id for h in hits] == ["diagonal", "orthogonal", "opposite"]
    assert hits[0].score == pytest.approx(2**-0.5, abs=1e-6)


def test_similar_returns_exactly_k_hits_when_more_than_k_others_exist(store, embedder):
    fill(store, embedder, [(f"id{i}", f"n{i}", unit(1, i)) for i in range(6)])
    s = Searcher(embedder, store)
    for k in (1, 3, 5):
        hits = s.similar("id0", k)
        assert len(hits) == k
        assert "id0" not in [h.id for h in hits]


def test_similar_keeps_an_exact_duplicate_of_the_item_but_not_the_item(store, embedder):
    fill(store, embedder, [("a", "A", basis(0)), ("twin", "Twin", basis(0)), ("b", "B", basis(1))])
    hits = Searcher(embedder, store).similar("a", k=5)
    assert [h.id for h in hits] == ["twin", "b"]
    assert hits[0].score == pytest.approx(1.0)


def test_similar_with_an_unknown_id_raises(ranked):
    with pytest.raises(UnknownItem):
        ranked.similar("nope", k=3)


def test_resolve_accepts_an_id(ranked):
    assert ranked.resolve("diagonal") == ("diagonal", "Diagonal")


def test_resolve_accepts_a_unique_case_insensitive_name_fragment(store, embedder):
    fill(store, embedder, [("1", "Retro Poster", basis(0)), ("2", "Blue Chair", basis(1))])
    s = Searcher(embedder, store)
    assert s.resolve("retro") == ("1", "Retro Poster")
    assert s.resolve("CHAIR") == ("2", "Blue Chair")


def test_resolve_with_several_matches_raises_ambiguous_listing_them(store, embedder):
    fill(
        store,
        embedder,
        [("1", "Red Poster", basis(0)), ("2", "Blue poster", basis(1)), ("3", "Green Chair", basis(2))],
    )
    with pytest.raises(Ambiguous) as e:
        Searcher(embedder, store).resolve("POSTER")
    assert sorted(e.value.names) == ["Blue poster", "Red Poster"]


def test_resolve_with_no_match_raises_unknown_item(ranked):
    with pytest.raises(UnknownItem):
        ranked.resolve("zzz")


def test_an_id_wins_over_name_fragments(store, embedder):
    fill(store, embedder, [("cat", "Dog", basis(0)), ("2", "cat photo", basis(1)), ("3", "cat drawing", basis(2))])
    assert Searcher(embedder, store).resolve("cat") == ("cat", "Dog")


@pytest.mark.parametrize("call", [lambda s: s.text("q", 5), lambda s: s.similar("x", 5), lambda s: s.resolve("x")])
def test_empty_store_raises_index_empty(store, embedder, call):
    with pytest.raises(IndexEmpty):
        call(Searcher(embedder, store))


def test_vectors_of_another_model_do_not_count(store, embedder):
    store.put([Row(ImageRef("a", "A", "png", "s"), "other-model", embedder.dim, basis(0))])
    with pytest.raises(IndexEmpty):
        Searcher(embedder, store).text("q", 5)


def test_search_sees_an_image_added_by_a_later_sync(store, embedder):
    lib = FakeLibrary(refs(3))
    ix = Indexer(lib, embedder, store)
    ix.sync()
    embedder.answer("q", basis(0))
    embedder.near(FakeLibrary.blob_of("new"), basis(0))
    s = Searcher(embedder, store)
    assert "new" not in [h.id for h in s.text("q", k=10)]
    lib.add(ImageRef("new", "Newcomer", "png", "sig-new"))
    ix.sync()
    hits = s.text("q", k=10)
    assert hits[0].id == "new"
    assert len(hits) == 4
    assert s.resolve("newcomer") == ("new", "Newcomer")


def test_searcher_created_on_an_empty_store_works_after_the_first_sync(store, embedder):
    s = Searcher(embedder, store)
    with pytest.raises(IndexEmpty):
        s.text("q", 5)
    Indexer(FakeLibrary(refs(2)), embedder, store).sync()
    assert len(s.text("q", 5)) == 2


def test_search_does_not_return_images_removed_by_a_later_sync(store, embedder):
    lib = FakeLibrary(refs(3))
    ix = Indexer(lib, embedder, store)
    ix.sync()
    s = Searcher(embedder, store)
    assert len(s.text("q", 10)) == 3
    lib.remove("id1")
    ix.sync()
    assert "id1" not in [h.id for h in s.text("q", 10)]
    with pytest.raises(UnknownItem):
        s.similar("id1", 3)


def test_search_shows_a_name_changed_by_a_later_sync(store, embedder):
    lib = FakeLibrary(refs(3))
    ix = Indexer(lib, embedder, store)
    ix.sync()
    s = Searcher(embedder, store)
    s.text("q", 10)
    lib.rename("id1", "fresh name")
    ix.sync()
    assert "fresh name" in [h.name for h in s.text("q", 10)]
    assert s.resolve("fresh") == ("id1", "fresh name")
