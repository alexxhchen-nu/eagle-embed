"""serve: the documented HTTP interface, through the request handler and through a real socket."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from eagle_search.indexer import Indexer
from eagle_search.searcher import Searcher
from eagle_search.serve import MAX_K, Service, make_server
from eagle_search.store import MemoryStore, SqliteStore
from eagle_search.types import EmbedderError, ImageRef, Row
from tests.fakes import DIM, FakeEmbedder, FakeLibrary, basis, refs, unit


def build(store=None, items=None, embedder=None, library=None):
    store = store if store is not None else MemoryStore()
    embedder = embedder or FakeEmbedder()
    library = library or FakeLibrary(items if items is not None else refs(5))
    Indexer(library, embedder, store).sync()
    return Service(Searcher(embedder, store), embedder, store, library), embedder, store, library


def q(**kw):
    return {k: [str(v)] for k, v in kw.items()}


# ------------------------------------------------------------- handler


def test_health_reports_the_configured_space_only():
    svc, emb, store, lib = build()
    store.put([Row(ImageRef("old", "old", "png", "s"), "other-model", DIM, basis(0))])  # a different space
    status, body = svc.handle("/health", {})
    assert status == 200
    assert body == {"model": emb.name, "dim": emb.dim, "vectors": 5, "eagle": True}


def test_health_never_fails_when_eagle_is_unreachable():
    class Down(FakeLibrary):
        def available(self) -> bool:
            return False

    svc, *_ = build(library=Down(refs(2)))
    status, body = svc.handle("/health", {})
    assert status == 200 and body["eagle"] is False


def test_a_slow_eagle_check_in_health_never_blocks_searches():
    # Eagle busy or gone makes available() wait. /health used to ask it while holding the service lock, so every search queued behind it.
    release = threading.Event()
    asking = threading.Event()

    class Slow(FakeLibrary):
        def available(self) -> bool:
            asking.set()
            release.wait(10)
            return True

    svc, *_ = build(library=Slow(refs(3)))
    with ThreadPoolExecutor(max_workers=2) as pool:
        health = pool.submit(svc.handle, "/health", {})
        assert asking.wait(5), "health never asked Eagle"
        try:
            search = pool.submit(svc.handle, "/search", q(q="anything", k=2))
            status, _body = search.result(timeout=3)  # fails with TimeoutError if the lock is held
            assert status == 200
        finally:
            release.set()
        assert health.result(timeout=5)[0] == 200


def test_search_returns_best_first_with_id_name_score():
    emb = FakeEmbedder()
    lib = FakeLibrary(refs(3))
    emb.near(lib.blob_of("id0"), unit(1, 0))
    emb.near(lib.blob_of("id1"), unit(1, 1))
    emb.near(lib.blob_of("id2"), unit(0, 1))
    emb.answer("east", unit(1, 0))
    svc, *_ = build(embedder=emb, library=lib)
    status, body = svc.handle("/search", q(q="east", k=3))
    assert status == 200
    hits = body["results"]
    assert [h["id"] for h in hits] == ["id0", "id1", "id2"]
    assert set(hits[0]) == {"id", "name", "score"} and hits[0]["name"] == "name-id0"
    assert hits[0]["score"] == pytest.approx(1.0, abs=1e-5)
    assert hits[0]["score"] >= hits[1]["score"] >= hits[2]["score"]


def test_k_defaults_to_20_and_is_capped_at_100():
    svc, *_ = build(items=refs(150))
    assert len(svc.handle("/search", q(q="x"))[1]["results"]) == 20
    assert len(svc.handle("/search", q(q="x", k=5))[1]["results"]) == 5
    assert len(svc.handle("/search", q(q="x", k=10_000))[1]["results"]) == MAX_K


@pytest.mark.parametrize("query", [{}, {"q": [""]}, {"q": ["   "]}, q(q="x", k="abc"), q(q="x", k=0), q(q="x", k=-3)])
def test_bad_search_requests_are_400(query):
    svc, *_ = build()
    status, body = svc.handle("/search", query)
    assert status == 400 and "error" in body


def test_like_resolves_a_name_fragment_and_excludes_the_item():
    svc, *_ = build(items=refs(6))
    status, body = svc.handle("/like", q(id="name-id3", k=10))
    assert status == 200
    ids = [h["id"] for h in body["results"]]
    assert "id3" not in ids and len(ids) == 5


def test_like_accepts_an_id():
    svc, *_ = build()
    status, body = svc.handle("/like", q(id="id2", k=2))
    assert status == 200 and len(body["results"]) == 2


def test_like_with_several_matches_is_409_and_lists_them():
    svc, *_ = build()
    status, body = svc.handle("/like", q(id="name-id"))  # matches all five
    assert status == 409
    assert sorted(body["matches"]) == sorted(f"name-id{i}" for i in range(5))


def test_like_unknown_is_404_and_missing_param_is_400():
    svc, *_ = build()
    assert svc.handle("/like", q(id="zzz"))[0] == 404
    assert svc.handle("/like", {})[0] == 400


def test_unknown_path_is_404():
    svc, *_ = build()
    assert svc.handle("/nope", {})[0] == 404


def test_empty_index_is_503():
    svc, *_ = build(items=[])
    assert svc.handle("/search", q(q="x"))[0] == 503
    assert svc.handle("/like", q(id="x"))[0] == 503


def test_embedding_service_failure_is_502():
    class Broken(FakeEmbedder):
        broken = False

        def query(self, text):
            if self.broken:
                raise EmbedderError("upstream down")
            return super().query(text)

    emb = Broken()
    svc, *_ = build(embedder=emb)
    emb.broken = True
    status, body = svc.handle("/search", q(q="x"))
    assert status == 502 and "upstream down" in body["error"]
    assert svc.handle("/like", q(id="id1"))[0] == 200  # like needs no embedding call


# -------------------------------------------------------- real socket


@contextmanager
def running(service):
    server = make_server(service, "127.0.0.1", 0)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        t.join(timeout=5)


def fetch(url, method="GET"):
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_http_json_cors_and_non_ascii_query():
    emb = FakeEmbedder()
    emb.answer("复古海报", unit(1))
    svc, *_ = build(embedder=emb)
    with running(svc) as base:
        status, headers, raw = fetch(f"{base}/search?q={urllib.parse.quote('复古海报')}&k=2")
        assert status == 200
        assert headers["Access-Control-Allow-Origin"] == "*"
        assert headers["Content-Type"].startswith("application/json")
        assert len(json.loads(raw)["results"]) == 2
        assert emb.query_calls == ["复古海报"]  # decoded correctly end to end


def test_http_options_is_204_and_writes_are_405_without_a_settings_api():
    svc, *_ = build()
    with running(svc) as base:
        status, headers, _ = fetch(f"{base}/search", "OPTIONS")
        assert status == 204 and headers["Access-Control-Allow-Methods"] == "GET, POST, PUT, OPTIONS"
        assert headers["Access-Control-Allow-Headers"] == "Content-Type, X-Embed-Token"
        for method in ("POST", "PUT", "DELETE"):
            assert fetch(f"{base}/search?q=x", method)[0] == 405


def test_http_error_bodies_are_json():
    svc, *_ = build()
    with running(svc) as base:
        status, _, raw = fetch(f"{base}/search")
        assert status == 400 and "error" in json.loads(raw)


def test_search_sees_vectors_written_by_another_process_without_restart(tmp_path):
    """The long-running server must notice an indexing run done elsewhere (another connection to the file)."""
    path = tmp_path / "shared.db"
    emb = FakeEmbedder()
    lib = FakeLibrary(refs(3))
    reader = SqliteStore(path)
    writer = SqliteStore(path)
    Indexer(lib, emb, writer).sync()
    svc = Service(Searcher(emb, reader), emb, reader, lib)
    with running(svc) as base:
        assert len(json.loads(fetch(f"{base}/search?q=x&k=50")[2])["results"]) == 3
        lib.add(ImageRef("new1", "fresh-image", "png", "sig-new1"))
        Indexer(lib, emb, writer).sync()  # "another process" indexes
        names = [h["name"] for h in json.loads(fetch(f"{base}/search?q=x&k=50")[2])["results"]]
        assert "fresh-image" in names and len(names) == 4
        assert json.loads(fetch(f"{base}/health")[2])["vectors"] == 4


def test_concurrent_requests_are_all_answered(tmp_path):
    store = SqliteStore(tmp_path / "c.db")
    svc, *_ = build(store=store, items=refs(40))
    with running(svc) as base:
        def one(i):
            return fetch(f"{base}/search?q=term{i}&k=5")[0]

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(one, range(48)))
    assert statuses == [200] * 48


def test_available_gives_up_on_an_eagle_that_accepts_but_never_answers():
    import socket
    import time

    from eagle_search.library import AVAILABLE_TIMEOUT, EagleApi

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)  # accepts the connection at the OS level and never writes: how a busy Eagle looks
    try:
        started = time.monotonic()
        assert EagleApi(f"http://127.0.0.1:{srv.getsockname()[1]}").available() is False
        assert time.monotonic() - started < AVAILABLE_TIMEOUT + 2  # the default is 120 seconds per attempt
    finally:
        srv.close()
