"""Embedding adapters against a local stub: the request each one sends and how it parses the reply.

No real API is called. The Jina adapter is checked against Jina's published request schema only;
a live run needs a Jina key (`eagle_embed.py check`)."""
from __future__ import annotations

import base64

import numpy as np
import pytest

from eagle_search.config import EmbedSettings
from eagle_search.embedder import GeminiEmbedder, JinaEmbedder, make_embedder
from eagle_search.types import EmbedderError
from tests.stubserver import stub_server

KEY_ENV = "EAGLE_TEST_EMBED_KEY"


def settings(base_url: str, provider="gemini", model="gemini-embedding-2", dim=4, key_env=KEY_ENV) -> EmbedSettings:
    return EmbedSettings(provider, model, dim, base_url, key_env)


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv(KEY_ENV, "test-key-123")


# ---------------------------------------------------------------- Gemini


def gemini_reply(seen):
    n = len(seen.body["requests"])
    return 200, {"embeddings": [{"values": [3.0, 4.0, 0.0, 0.0]} for _ in range(n)]}  # norm 5: adapter must normalise


def test_gemini_images_request_and_unit_vectors():
    with stub_server(gemini_reply) as stub:
        e = GeminiEmbedder(settings(stub.base_url))
        out = e.images([b"\xff\xd8one", b"\xff\xd8two"])
        (req,) = stub.requests
    assert req.path == "/models/gemini-embedding-2:batchEmbedContents"
    assert req.headers["x-goog-api-key"] == "test-key-123"
    reqs = req.body["requests"]
    assert len(reqs) == 2 and all(r["output_dimensionality"] == 4 for r in reqs)
    part = reqs[0]["content"]["parts"][0]["inline_data"]
    assert part["mime_type"] == "image/jpeg" and base64.b64decode(part["data"]) == b"\xff\xd8one"
    assert len(out) == 2 and all(abs(float(np.linalg.norm(v)) - 1.0) < 1e-6 for v in out)
    assert np.allclose(out[0], [0.6, 0.8, 0, 0])


def test_gemini_query_uses_search_prefix_and_no_image_part():
    with stub_server(gemini_reply) as stub:
        GeminiEmbedder(settings(stub.base_url)).query("retro poster")
        (req,) = stub.requests
    parts = req.body["requests"][0]["content"]["parts"]
    assert parts == [{"text": "task: search result | query: retro poster"}]


def test_gemini_uses_the_configured_base_url_and_model():
    with stub_server(gemini_reply) as stub:
        GeminiEmbedder(settings(stub.base_url + "/proxy", model="gemini-embedding-2")).query("x")
        assert stub.requests[0].path == "/proxy/models/gemini-embedding-2:batchEmbedContents"


def test_gemini_wrong_number_of_embeddings_is_an_error():
    with stub_server(lambda s: (200, {"embeddings": []})) as stub:
        with pytest.raises(EmbedderError):
            GeminiEmbedder(settings(stub.base_url)).images([b"a"])


def test_gemini_http_error_surfaces_as_embedder_error_without_the_key():
    with stub_server(lambda s: (400, {"error": {"message": "bad request"}})) as stub:
        with pytest.raises(EmbedderError) as e:
            GeminiEmbedder(settings(stub.base_url)).query("x")
    assert "400" in str(e.value) and "test-key-123" not in str(e.value)


def test_missing_key_names_the_variable_and_sends_nothing():
    with stub_server(gemini_reply) as stub:
        e = GeminiEmbedder(settings(stub.base_url, key_env="EAGLE_TEST_NO_SUCH_KEY"))
        with pytest.raises(EmbedderError) as err:
            e.query("x")
        assert stub.requests == []
    assert "EAGLE_TEST_NO_SUCH_KEY" in str(err.value)


# ------------------------------------------------------------------ Jina


def jina_reply(seen):
    n = len(seen.body["input"])
    # deliberately out of order: the adapter must sort by "index"
    data = [{"index": i, "embedding": [float(i + 1), 0.0, 0.0, 0.0]} for i in reversed(range(n))]
    return 200, {"data": data}


def test_jina_image_request_shape_and_ordering():
    with stub_server(jina_reply) as stub:
        e = JinaEmbedder(settings(stub.base_url, "jina", "jina-embeddings-v4"))
        out = e.images([b"AAA", b"BBB", b"CCC"])
        (req,) = stub.requests
    assert req.path == "/embeddings"
    assert req.headers["authorization"] == "Bearer test-key-123"
    b = req.body
    assert (b["model"], b["dimensions"], b["task"], b["embedding_type"]) == ("jina-embeddings-v4", 4, "retrieval.passage", "float")
    assert b["input"] == [{"image": base64.b64encode(x).decode()} for x in (b"AAA", b"BBB", b"CCC")]
    assert len(out) == 3 and all(np.allclose(v, [1, 0, 0, 0]) for v in out)  # unit vectors, in request order


def test_jina_query_uses_the_query_task():
    with stub_server(jina_reply) as stub:
        JinaEmbedder(settings(stub.base_url, "jina", "jina-embeddings-v4")).query("复古海报")
        b = stub.requests[0].body
    assert b["input"] == [{"text": "复古海报"}] and b["task"] == "retrieval.query"


def test_jina_clip_v2_leaves_task_unset_for_images_but_sets_it_for_queries():
    with stub_server(jina_reply) as stub:
        e = JinaEmbedder(settings(stub.base_url, "jina", "jina-clip-v2"))
        e.images([b"A"])
        e.query("x")
        img, qry = (r.body for r in stub.requests)
    assert "task" not in img
    assert qry["task"] == "retrieval.query"


@pytest.mark.parametrize("bad", [{}, {"data": "nope"}, {"data": [{"no_embedding": 1}]}, {"data": []}])
def test_jina_malformed_reply_is_an_embedder_error(bad):
    with stub_server(lambda s: (200, bad)) as stub:
        with pytest.raises(EmbedderError):
            JinaEmbedder(settings(stub.base_url, "jina", "jina-embeddings-v4")).images([b"A"])


def test_make_embedder_selects_the_adapter_from_the_provider():
    assert isinstance(make_embedder(settings("http://x", "gemini")), GeminiEmbedder)
    assert isinstance(make_embedder(settings("http://x", "jina", "jina-embeddings-v4")), JinaEmbedder)
    with pytest.raises(EmbedderError):
        make_embedder(settings("http://x", "nope"))


def test_embedder_name_and_dim_identify_the_vector_space():
    e = make_embedder(settings("http://x", "gemini", dim=768))
    assert (e.name, e.dim) == ("gemini-embedding-2", 768)
