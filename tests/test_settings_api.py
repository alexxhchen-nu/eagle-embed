"""Settings API: reading and writing the [embed] configuration through `serve`.

Every test uses temp files, the fakes and (for the real-socket ones) a loopback server; no network, no real key."""
from __future__ import annotations

import http.client
import json
import threading
import time
import tomllib
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from eagle_search import cli
from eagle_search.config import (
    ConfigError,
    EmbedSettings,
    load,
    load_with_sources,
    read_secret,
    token_path,
    validate_embed,
)
from eagle_search.embedder import make_embedder
from eagle_search.index_job import IndexJob
from eagle_search.indexer import Indexer
from eagle_search.lock import one_index_at_a_time
from eagle_search.searcher import Searcher
from eagle_search.serve import Service, make_server
from eagle_search.settings_api import MAX_BODY, SettingsApi, edit_embed_section, edit_secret, ensure_token
from eagle_search.store import MemoryStore
from eagle_search.types import EmbedderError, LibraryUnavailable
from tests.fakes import FakeEmbedder, FakeLibrary, basis, refs
from tests.stubserver import stub_server
from tests.test_serve import running

TOKEN = "t0k3n" * 12
TYPED = "AIza-typed-secret-key"
STORED = "AIza-stored-secret-key"
HOST = "127.0.0.1:8737"

CONFIG = """\
# my settings
[embed]
provider = "gemini"            # keep me
model = "gemini-embedding-2"
dim = 128

# where vectors live
[store]
path = 'D:\\Eagle\\x.db'   # keep store

[eagle]
url = "http://localhost:41595"

[serve]
port = 9001   # keep serve
"""

ROUTES = [
    ("GET", "/config"),
    ("PUT", "/config"),
    ("POST", "/config/test"),
    ("POST", "/config/reload"),
    ("POST", "/index"),
    ("GET", "/index/status"),
]


def embed(**kw):
    return {
        "provider": "gemini",
        "model": "gemini-embedding-2",
        "dim": 128,
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "api_key_env": "GEMINI_API_KEY",
        **kw,
    }


class Checkable(FakeEmbedder):
    """Passes `check` (the red image is nearest the query) and records the key it was built with."""

    def __init__(self, cfg: EmbedSettings, key: str | None):
        super().__init__(cfg.model, cfg.dim)
        self.key = key

    def images(self, blobs):
        if len(blobs) == 2:  # run_check sends [red, blue]
            return [basis(0, self.dim), basis(1, self.dim)]
        return super().images(blobs)

    def query(self, text):
        return basis(0, self.dim)


class Factory:
    def __init__(self):
        self.built: list[Checkable] = []

    def __call__(self, cfg: EmbedSettings, key: str | None = None):
        e = Checkable(cfg, key)
        self.built.append(e)
        return e

    @property
    def last(self) -> Checkable:
        return self.built[-1]


class GatedEmbedder(FakeEmbedder):
    """Once `gated`, every images() call waits for `release`, so a test can look at a run that is in progress."""

    def __init__(self):
        super().__init__("gemini-embedding-2", 128)
        self.gated = False
        self.entered = threading.Event()
        self.release = threading.Event()

    def images(self, blobs):
        if self.gated:
            self.entered.set()
            assert self.release.wait(10), "the test never released the embedder"
        return super().images(blobs)


class FlakyLibrary(FakeLibrary):
    """A library that raises `error` from images() while it is set (Eagle closed, or answering in a new shape)."""

    error: Exception | None = None

    def images(self):
        if self.error:
            raise self.error
        return super().images()


class Rig(SimpleNamespace):
    def snapshot(self):
        """Everything a request must not change when it is refused."""
        return (
            self.config.read_bytes() if self.config.exists() else None,
            self.secrets.read_bytes() if self.secrets.exists() else None,
            self.svc.embedder.name,
            self.svc.embedder.dim,
        )


def rig(tmp_path, config: str | None = CONFIG, secrets: str | None = None, env=None, items=5, factory=None, emb=None, lib=None, job_store=None) -> Rig:
    cfg = tmp_path / "config.toml"
    if config is not None:
        cfg.write_bytes(config.encode("utf-8"))
    sec = tmp_path / "secrets.env"
    if secrets is not None:
        sec.write_bytes(secrets.encode("utf-8"))
    full_env = {"EAGLE_EMBED_CONFIG": str(cfg), "EAGLE_EMBED_SECRETS": str(sec), **(env or {})}
    factory = factory or Factory()
    store, lib = MemoryStore(), lib or FakeLibrary(refs(items))
    emb = emb or FakeEmbedder("gemini-embedding-2", 128)
    Indexer(lib, emb, store).sync()
    db = tmp_path / "v.db"  # only its lock file is used: the index job's store is the in-memory one
    job = IndexJob(lib, db, job_store or (lambda _path: store))
    svc = Service(Searcher(emb, store), emb, store, lib, SettingsApi(TOKEN, full_env, factory), job)
    return Rig(svc=svc, config=cfg, secrets=sec, env=full_env, factory=factory, store=store, lib=lib, job=job, db=db)


def call(r: Rig, method, path, body=None, token=TOKEN, host=HOST):
    headers = {"Host": host}
    if token is not None:
        headers["X-Embed-Token"] = token
    raw = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else b""
    return r.svc.admin(method, path, headers, lambda: raw)


def toml_of(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ token and Host


@pytest.mark.parametrize("method,path", ROUTES)
@pytest.mark.parametrize("token", [None, "", "wrong", TOKEN[:-1], TOKEN + "x"])
def test_every_settings_route_needs_the_token_and_changes_nothing_without_it(tmp_path, method, path, token):
    r = rig(tmp_path)
    before = r.snapshot()
    status, body = call(r, method, path, {"embed": embed(dim=256), "api_key": TYPED}, token=token)
    assert status == 401 and "error" in body and TYPED not in json.dumps(body)
    assert r.snapshot() == before
    assert not r.factory.built  # nothing was even built, so no embedding call could be made


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8737", "127.0.0.1.evil.example", "localhost.evil.example", "", "10.0.0.5:8737", "[::2]"])
@pytest.mark.parametrize("method,path", ROUTES)
def test_a_foreign_host_header_is_403_even_with_the_token(tmp_path, method, path, host):
    r = rig(tmp_path)
    before = r.snapshot()
    status, _ = call(r, method, path, {"embed": embed(dim=256)}, host=host)
    assert status == 403
    assert r.snapshot() == before


@pytest.mark.parametrize("host", ["127.0.0.1:8737", "127.0.0.1", "localhost:8737", "localhost", "LOCALHOST:1", "[::1]:8737", "[::1]"])
def test_loopback_host_headers_are_accepted(tmp_path, host):
    assert call(rig(tmp_path), "GET", "/config", host=host)[0] == 200


def test_wrong_method_is_405(tmp_path):
    r = rig(tmp_path)
    assert call(r, "POST", "/config")[0] == 405
    assert call(r, "DELETE", "/config")[0] == 405
    assert call(r, "GET", "/config/test")[0] == 405
    assert call(r, "PUT", "/config/reload")[0] == 405


# ------------------------------------------------------------------ GET /config


def test_get_config_describes_what_is_in_effect_and_never_the_key(tmp_path):
    r = rig(tmp_path, secrets=f"GEMINI_API_KEY={STORED}\n")
    status, body = call(r, "GET", "/config")
    assert status == 200
    assert body["embed"] == embed()
    assert body["key_present"] is True
    assert body["sources"] == {"provider": "file", "model": "file", "dim": "file", "base_url": "default", "api_key_env": "default"}
    assert body["locked"] == []
    assert body["catalog"]["gemini"]["models"] == {"gemini-embedding-2": [128, 3072]}
    assert body["catalog"]["gemini"]["defaults"] == {
        "model": "gemini-embedding-2",
        "dim": 1536,
        "api_key_env": "GEMINI_API_KEY",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
    }
    assert body["catalog"]["jina"]["models"]["jina-clip-v2"] == [1, 1024]
    assert set(body["catalog"]["jina"]["models"]) == {"jina-embeddings-v4", "jina-clip-v2", "jina-embeddings-v5-omni-small", "jina-embeddings-v5-omni-nano"}
    assert body["config_path"] == str(r.config) and body["secrets_path"] == str(r.secrets)
    assert body["running"] == {"model": "gemini-embedding-2", "dim": 128}
    assert body["vectors"] == 5
    assert STORED not in json.dumps(body)


def test_key_present_is_false_for_a_missing_or_placeholder_key(tmp_path):
    assert call(rig(tmp_path), "GET", "/config")[1]["key_present"] is False
    r = rig(tmp_path, secrets="GEMINI_API_KEY=PASTE_YOUR_KEY_HERE\n")
    assert call(r, "GET", "/config")[1]["key_present"] is False


def test_get_config_reports_environment_values_as_locked(tmp_path):
    r = rig(tmp_path, env={"EAGLE_EMBED_DIM": "256", "EAGLE_EMBED_API_KEY_ENV": "MY_KEY"})
    _, body = call(r, "GET", "/config")
    assert body["embed"]["dim"] == 256 and body["embed"]["api_key_env"] == "MY_KEY"
    assert body["locked"] == ["dim", "api_key_env"]
    assert body["sources"]["dim"] == "env" and body["sources"]["model"] == "file"


def test_a_broken_config_file_is_a_server_side_500_with_the_reason(tmp_path):
    r = rig(tmp_path, config="[embed\n")
    status, body = call(r, "GET", "/config")
    assert status == 500 and "config.toml" in body["error"]


# ------------------------------------------------------------------ PUT /config: the file


def test_put_updates_embed_and_keeps_everything_else(tmp_path):
    r = rig(tmp_path)
    before = toml_of(r.config)
    want = embed(provider="jina", model="jina-clip-v2", dim=512, base_url="https://gw.example/v1/", api_key_env="MY_JINA_KEY")
    status, body = call(r, "PUT", "/config", {"embed": want})
    assert status == 200
    text = r.config.read_text(encoding="utf-8")
    after = tomllib.loads(text)
    assert after["embed"] == {**want, "base_url": "https://gw.example/v1"}  # trailing slash trimmed, as load does
    assert {k: v for k, v in after.items() if k != "embed"} == {k: v for k, v in before.items() if k != "embed"}
    for kept in ("# my settings", "# where vectors live", "# keep me", "# keep store", "# keep serve", "'D:\\Eagle\\x.db'"):
        assert kept in text
    assert load(env=r.env).embed == EmbedSettings("jina", "jina-clip-v2", 512, "https://gw.example/v1", "MY_JINA_KEY")
    assert body["embed"]["model"] == "jina-clip-v2" and body["running"] == {"model": "jina-clip-v2", "dim": 512}


def test_put_keeps_windows_line_endings(tmp_path):
    r = rig(tmp_path, config=CONFIG.replace("\n", "\r\n"))
    assert call(r, "PUT", "/config", {"embed": embed(dim=256)})[0] == 200
    raw = r.config.read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")
    assert toml_of(r.config)["embed"]["dim"] == 256


def test_put_creates_the_file_and_its_folders(tmp_path):
    r = rig(tmp_path, config=None, env={"EAGLE_EMBED_CONFIG": str(tmp_path / "deep" / "er" / "config.toml")})
    assert call(r, "PUT", "/config", {"embed": embed(dim=256)})[0] == 200
    assert tomllib.loads((tmp_path / "deep/er/config.toml").read_text(encoding="utf-8")) == {"embed": embed(dim=256)}


def test_put_adds_the_section_when_the_file_has_none(tmp_path):
    other = '# only other settings\n[serve]\nport = 9001\n'
    r = rig(tmp_path, config=other)
    assert call(r, "PUT", "/config", {"embed": embed(dim=256)})[0] == 200
    text = r.config.read_text(encoding="utf-8")
    assert text.startswith(other)
    assert tomllib.loads(text) == {"serve": {"port": 9001}, "embed": embed(dim=256)}


def test_put_inserts_missing_keys_inside_a_partial_section(tmp_path):
    r = rig(tmp_path, config='[embed]\ndim = 128   # small\n\n# next\n[store]\npath = "x.db"\n')
    assert call(r, "PUT", "/config", {"embed": embed(dim=256)})[0] == 200
    text = r.config.read_text(encoding="utf-8")
    assert tomllib.loads(text) == {"embed": embed(dim=256), "store": {"path": "x.db"}}
    assert text.index("[embed]") < text.index("api_key_env") < text.index("# next") < text.index("[store]")
    assert "# small" in text


@pytest.mark.parametrize("config", ['embed = { provider = "gemini" }\n', '[embed.extra]\nx = 1\n'])
def test_put_refuses_to_guess_when_it_cannot_edit_the_file_safely(tmp_path, config):
    r = rig(tmp_path, config=config)
    before = r.snapshot()
    status, body = call(r, "PUT", "/config", {"embed": embed(dim=256)})
    assert status == 500 and body["error"]
    assert r.snapshot() == before


def test_put_never_overwrites_a_file_it_cannot_parse(tmp_path):
    r = rig(tmp_path, config="[embed\ndim = 1\n")
    before = r.snapshot()
    assert call(r, "PUT", "/config", {"embed": embed(dim=256)})[0] == 500
    assert r.snapshot() == before


def test_a_string_with_quotes_and_backslashes_round_trips():
    text = edit_embed_section("", {"base_url": 'http://h/"q"\\x\x01', "dim": 3})
    assert tomllib.loads(text) == {"embed": {"base_url": 'http://h/"q"\\x\x01', "dim": 3}}


# ------------------------------------------------------------------ PUT /config: the key


def test_the_key_goes_to_secrets_env_only_and_is_never_echoed(tmp_path):
    secrets = "# mise secrets\nOTHER=1\nGEMINI_API_KEY=PASTE_YOUR_KEY_HERE\nTAIL=2\n"
    r = rig(tmp_path, secrets=secrets)
    replies = [call(r, "PUT", "/config", {"embed": embed(dim=256), "api_key": f"  {TYPED}  "})]
    replies.append(call(r, "GET", "/config"))
    replies.append(call(r, "POST", "/config/test", {"embed": embed(dim=256)}))
    replies.append(call(r, "POST", "/config/reload"))
    assert [s for s, _ in replies] == [200, 200, 200, 200]
    assert r.secrets.read_text(encoding="utf-8") == f"# mise secrets\nOTHER=1\nGEMINI_API_KEY={TYPED}\nTAIL=2\n"
    assert TYPED not in r.config.read_text(encoding="utf-8")
    assert all(TYPED not in json.dumps(b) for _, b in replies)
    assert replies[1][1]["key_present"] is True
    assert read_secret("GEMINI_API_KEY", env={}, secrets=r.secrets) == TYPED


def test_a_key_is_appended_under_the_name_api_key_env_gives(tmp_path):
    r = rig(tmp_path, secrets="OTHER=1")
    assert call(r, "PUT", "/config", {"embed": embed(api_key_env="MY_GATEWAY_KEY"), "api_key": TYPED})[0] == 200
    assert r.secrets.read_text(encoding="utf-8") == f"OTHER=1\nMY_GATEWAY_KEY={TYPED}\n"


def test_a_key_creates_secrets_env_when_missing_and_blank_keeps_the_stored_one(tmp_path):
    r = rig(tmp_path)
    assert call(r, "PUT", "/config", {"embed": embed(), "api_key": ""})[0] == 200
    assert not r.secrets.exists()
    assert call(r, "PUT", "/config", {"embed": embed(), "api_key": TYPED})[0] == 200
    assert call(r, "PUT", "/config", {"embed": embed(dim=256), "api_key": None})[0] == 200
    assert r.secrets.read_text(encoding="utf-8") == f"GEMINI_API_KEY={TYPED}\n"


def test_secrets_env_keeps_its_line_endings():
    assert edit_secret("A=1\r\nK=old\r\n", "K", "new") == "A=1\r\nK=new\r\n"
    assert edit_secret("A=1\r\n", "K", "new") == "A=1\r\nK=new\r\n"
    assert edit_secret("", "K", "new") == "K=new\n"
    assert edit_secret("KK=1\n", "K", "new") == "KK=1\nK=new\n"  # a longer name is a different variable


@pytest.mark.parametrize("key", ["abc\nEVIL=1", "a b", 'a"b', "a'b", "a#b", "a$b", "a\\b", "ключ", "a\x00b", "x" * 5000, 5])
def test_a_key_secrets_env_cannot_hold_is_refused_and_nothing_is_written(tmp_path, key):
    r = rig(tmp_path, secrets="OTHER=1\n")
    before = r.snapshot()
    status, body = call(r, "PUT", "/config", {"embed": embed(dim=256), "api_key": key})
    assert status == 400
    assert isinstance(key, int) or key not in json.dumps(body)
    assert r.snapshot() == before


# ------------------------------------------------------------------ PUT /config: rules


@pytest.mark.parametrize(
    "bad",
    [
        embed(dim=127),
        embed(dim=3073),
        embed(dim="1536"),
        embed(dim=True),
        embed(dim=1536.5),
        embed(provider="nope"),
        embed(model="gemini-embedding-001"),
        embed(provider="jina", model="gemini-embedding-2"),
        embed(api_key_env="lower-case"),
        embed(api_key_env=""),
        embed(base_url="ftp://x"),
        embed(base_url="generativelanguage.googleapis.com"),
        embed(model=5),
        {k: v for k, v in embed().items() if k != "dim"},
        {**embed(), "extra": 1},
        "gemini",
        None,
    ],
)
def test_invalid_settings_are_400_and_change_nothing(tmp_path, bad):
    r = rig(tmp_path)
    before = r.snapshot()
    status, body = call(r, "PUT", "/config", {"embed": bad, "api_key": TYPED})
    assert status == 400 and body["error"]
    assert TYPED not in json.dumps(body)
    assert r.snapshot() == before


@pytest.mark.parametrize("raw", [b"", b"not json", b"[1]", b'"x"', b"\xff\xfe", b'{"embed": {}, "other": 1}'])
def test_a_body_that_is_not_the_documented_object_is_400(tmp_path, raw):
    r = rig(tmp_path)
    before = r.snapshot()
    assert call(r, "PUT", "/config", raw)[0] == 400
    assert call(r, "POST", "/config/test", raw)[0] == 400
    assert r.snapshot() == before


def test_a_value_forced_by_the_environment_cannot_be_changed(tmp_path):
    r = rig(
        tmp_path,
        config='[embed]\nprovider = "jina"\nmodel = "jina-clip-v2"\ndim = 128\n',
        env={"EAGLE_EMBED_MODEL": "jina-embeddings-v4"},
    )
    _, got = call(r, "GET", "/config")
    assert got["locked"] == ["model"] and got["embed"]["model"] == "jina-embeddings-v4"
    before = r.snapshot()
    status, body = call(r, "PUT", "/config", {"embed": embed(provider="jina", model="jina-clip-v2", dim=128, base_url="https://api.jina.ai/v1", api_key_env="JINA_API_KEY"), "api_key": TYPED})
    assert status == 409 and "EAGLE_EMBED_MODEL" in body["error"]
    assert r.snapshot() == before  # not even the key was stored


def test_a_locked_value_sent_back_unchanged_is_fine_and_the_file_keeps_its_own(tmp_path):
    r = rig(
        tmp_path,
        config='[embed]\nprovider = "jina"\nmodel = "jina-clip-v2"\ndim = 128\n',
        env={"EAGLE_EMBED_MODEL": "jina-embeddings-v4"},
    )
    want = embed(provider="jina", model="jina-embeddings-v4", dim=512, base_url="https://api.jina.ai/v1", api_key_env="JINA_API_KEY")
    status, body = call(r, "PUT", "/config", {"embed": want})
    assert status == 200 and body["embed"]["model"] == "jina-embeddings-v4"
    assert toml_of(r.config)["embed"]["model"] == "jina-clip-v2"  # the environment still wins; the file's value is not rewritten
    assert toml_of(r.config)["embed"]["dim"] == 512


# ------------------------------------------------------------------ hot reload


def test_saving_changes_what_the_running_service_embeds_with(tmp_path):
    r = rig(tmp_path)
    with running(r.svc) as base:
        assert api(base, "GET", "/health")[2] == {"model": "gemini-embedding-2", "dim": 128, "vectors": 5, "eagle": True}
        status, _, body = api(base, "PUT", "/config", {"embed": embed(dim=256)}, token=TOKEN)
        assert status == 200 and body["running"] == {"model": "gemini-embedding-2", "dim": 256}
        assert api(base, "GET", "/health")[2] == {"model": "gemini-embedding-2", "dim": 256, "vectors": 0, "eagle": True}
        status, _, err = api(base, "GET", "/search?q=x")
        assert status == 503 and "gemini-embedding-2 @ 256" in err["error"]
        assert api(base, "GET", "/config", token=TOKEN)[2]["embed"]["dim"] == 256


def test_reload_picks_up_a_hand_edited_file(tmp_path):
    r = rig(tmp_path)
    r.config.write_text(CONFIG.replace("dim = 128", "dim = 512"), encoding="utf-8")
    _, stale = call(r, "GET", "/config")
    assert stale["embed"]["dim"] == 512 and stale["running"]["dim"] == 128  # edited, not yet loaded
    status, body = call(r, "POST", "/config/reload")
    assert status == 200 and body["running"]["dim"] == 512 and body["vectors"] == 0
    assert r.svc.handle("/health", {})[1]["dim"] == 512


def test_reload_of_a_broken_file_keeps_the_running_embedder(tmp_path):
    r = rig(tmp_path)
    r.config.write_text("[embed\n", encoding="utf-8")
    assert call(r, "POST", "/config/reload")[0] == 500
    assert r.svc.handle("/health", {})[1]["dim"] == 128


def test_reindex_is_needed_until_the_new_space_has_vectors(tmp_path):
    r = rig(tmp_path)
    same = call(r, "PUT", "/config", {"embed": embed()})[1]
    assert same["reindex_needed"] is False and same["vectors"] == 5
    changed = call(r, "PUT", "/config", {"embed": embed(dim=256)})[1]
    assert changed["reindex_needed"] is True and changed["vectors"] == 0
    Indexer(r.lib, r.factory.last, r.store).sync()  # `index`, run with the embedder now in use
    again = call(r, "PUT", "/config", {"embed": embed(dim=256)})[1]
    assert again["reindex_needed"] is False and again["vectors"] == 5


# ------------------------------------------------------------------ POST /config/test


def test_the_test_uses_the_typed_key_and_saves_nothing(tmp_path):
    r = rig(tmp_path, secrets=f"GEMINI_API_KEY={STORED}\n")
    before = r.snapshot()
    status, body = call(r, "POST", "/config/test", {"embed": embed(dim=256, model="gemini-embedding-2"), "api_key": TYPED})
    assert status == 200 and body["ok"] is True and body["lines"]
    assert [(e.dim, e.key) for e in r.factory.built] == [(256, TYPED)]
    assert r.snapshot() == before
    assert TYPED not in json.dumps(body)
    assert call(r, "GET", "/config")[1]["embed"]["dim"] == 128  # still the saved value


def test_the_test_falls_back_to_the_stored_key_of_the_candidate_variable(tmp_path):
    r = rig(tmp_path, secrets=f"GEMINI_API_KEY={STORED}\nMY_KEY=other\n")
    call(r, "POST", "/config/test", {"embed": embed()})
    call(r, "POST", "/config/test", {"embed": embed(api_key_env="MY_KEY")})
    call(r, "POST", "/config/test", {"embed": embed(api_key_env="NOT_STORED")})
    assert [e.key for e in r.factory.built] == [STORED, "other", None]


def test_a_failing_provider_is_a_200_with_ok_false_and_the_key_is_masked(tmp_path):
    def broken(cfg, key=None):
        raise EmbedderError(f"HTTP 403 from {cfg.base_url}: API key {key} rejected")

    r = rig(tmp_path, factory=broken)
    status, body = call(r, "POST", "/config/test", {"embed": embed(), "api_key": TYPED})
    assert status == 200 and body["ok"] is False
    assert body["lines"][0].startswith("FAIL HTTP 403") and TYPED not in json.dumps(body) and "***" in body["lines"][0]


def test_a_gateway_that_answers_in_an_unexpected_shape_is_reported_not_dropped(tmp_path):
    class Odd(Checkable):
        def images(self, blobs):
            raise KeyError("values")

    r = rig(tmp_path, factory=lambda cfg, key=None: Odd(cfg, key))
    status, body = call(r, "POST", "/config/test", {"embed": embed()})
    assert status == 200 and body["ok"] is False and "KeyError" in body["lines"][0]


def test_a_failed_check_is_reported_as_not_ok(tmp_path):
    class Wrong(Checkable):
        def query(self, text):
            return basis(1, self.dim)  # nearer the blue image

    r = rig(tmp_path, factory=lambda cfg, key=None: Wrong(cfg, key))
    status, body = call(r, "POST", "/config/test", {"embed": embed()})
    assert status == 200 and body["ok"] is False and any(ln.startswith("FAIL") for ln in body["lines"])


def test_the_test_validates_the_candidate_first(tmp_path):
    r = rig(tmp_path)
    assert call(r, "POST", "/config/test", {"embed": embed(dim=1)})[0] == 400
    assert not r.factory.built


def test_the_real_embedder_sends_the_typed_key_then_the_stored_one(tmp_path, monkeypatch):
    monkeypatch.delenv("EAGLE_TEST_KEY", raising=False)
    monkeypatch.setenv("EAGLE_EMBED_SECRETS", str(tmp_path / "secrets.env"))
    dim = 128

    def reply(seen):
        n = len(seen.body["requests"])
        vecs = [[1.0] + [0.0] * (dim - 1), [0.0, 1.0] + [0.0] * (dim - 2)] if n == 2 else [[1.0] + [0.0] * (dim - 1)]
        return 200, {"embeddings": [{"values": v} for v in vecs]}

    with stub_server(reply) as stub:
        r = rig(tmp_path, secrets="EAGLE_TEST_KEY=stored-key\n", factory=make_embedder)
        body = {"embed": embed(base_url=stub.base_url, api_key_env="EAGLE_TEST_KEY")}
        before = r.snapshot()
        got = call(r, "POST", "/config/test", {**body, "api_key": "typed-key"})[1]
        assert got["ok"] is True, got
        assert {s.headers["x-goog-api-key"] for s in stub.requests} == {"typed-key"}
        stub.requests.clear()
        assert call(r, "POST", "/config/test", body)[1]["ok"] is True
        assert {s.headers["x-goog-api-key"] for s in stub.requests} == {"stored-key"}
        assert r.snapshot() == before
        stub.requests.clear()
        r.secrets.write_text("", encoding="utf-8")
        got = call(r, "POST", "/config/test", body)[1]
        assert got["ok"] is False and "EAGLE_TEST_KEY is missing" in got["lines"][0] and not stub.requests


# ------------------------------------------------------------------ over a real socket


def api(base, method, path, body=None, token=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{base}{path}", data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    if token:
        req.add_header("X-Embed-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            raw, status, hdrs = r.read(), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        raw, status, hdrs = e.read(), e.code, dict(e.headers)
    return status, hdrs, (json.loads(raw) if raw else None)


@pytest.mark.parametrize("method,path", ROUTES)
def test_over_http_a_missing_or_wrong_token_is_401_and_nothing_changes(tmp_path, method, path):
    r = rig(tmp_path)
    before = r.snapshot()
    with running(r.svc) as base:
        body = {"embed": embed(dim=256), "api_key": TYPED}
        for token in (None, "wrong"):
            status, _, got = api(base, method, path, body, token=token)
            assert status == 401 and TYPED not in json.dumps(got)
    assert r.snapshot() == before


def test_over_http_a_foreign_host_header_is_403(tmp_path):
    r = rig(tmp_path)
    before = r.snapshot()
    with running(r.svc) as base:
        port = int(base.rsplit(":", 1)[1])
        for host in ("evil.example", f"evil.example:{port}"):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("PUT", "/config", json.dumps({"embed": embed(dim=256)}), {"Host": host, "X-Embed-Token": TOKEN})
            res = c.getresponse()
            assert res.status == 403
            res.read()
            c.close()
        assert api(base, "GET", "/config", token=TOKEN)[0] == 200  # the real Host works
    assert r.snapshot() == before


def test_read_routes_need_no_token(tmp_path):
    r = rig(tmp_path)
    with running(r.svc) as base:
        assert api(base, "GET", "/health")[0] == 200
        assert api(base, "GET", "/search?q=x&k=2")[0] == 200
        assert api(base, "GET", "/like?id=id1&k=2")[0] == 200


def test_preflight_is_open_and_names_the_methods_and_the_token_header(tmp_path):
    r = rig(tmp_path)
    with running(r.svc) as base:
        status, headers, _ = api(base, "OPTIONS", "/config")
    assert status == 204
    assert headers["Access-Control-Allow-Methods"] == "GET, POST, PUT, OPTIONS"
    assert headers["Access-Control-Allow-Headers"] == "Content-Type, X-Embed-Token"
    assert headers["Access-Control-Allow-Origin"] == "*"


def test_a_body_over_64_kb_is_413_and_changes_nothing(tmp_path):
    r = rig(tmp_path)
    before = r.snapshot()
    big = {"embed": embed(dim=256), "api_key": TYPED, "pad": "x" * (MAX_BODY + 10)}
    with running(r.svc) as base:
        status, _, got = api(base, "PUT", "/config", big, token=TOKEN)
        assert status == 413 and "error" in got
        assert api(base, "POST", "/config/test", big, token=TOKEN)[0] == 413
        assert r.snapshot() == before and not r.factory.built
        assert api(base, "PUT", "/config", {"embed": embed(dim=256), "api_key": TYPED}, token=TOKEN)[0] == 200  # a normal one still works


def test_other_methods_on_read_routes_stay_405_with_settings_enabled(tmp_path):
    r = rig(tmp_path)
    with running(r.svc) as base:
        for method in ("POST", "PUT", "DELETE"):
            assert api(base, method, "/search?q=x", {} if method != "DELETE" else None, token=TOKEN)[0] == 405


# ------------------------------------------------------------------ token file and config helpers


def test_ensure_token_creates_a_stable_64_hex_token(tmp_path):
    path = tmp_path / "a" / "serve.token"
    t = ensure_token(path)
    assert len(t) == 64 and int(t, 16) >= 0
    assert ensure_token(path) == t and path.read_text(encoding="utf-8").strip() == t
    path.write_text("\n", encoding="utf-8")  # an empty token must never be accepted
    assert ensure_token(path) != t and len(ensure_token(path)) == 64


def test_an_empty_token_is_refused():
    with pytest.raises(ValueError):
        SettingsApi("")


def test_token_path_follows_the_environment(tmp_path):
    assert token_path({"EAGLE_EMBED_TOKEN_FILE": str(tmp_path / "t")}) == tmp_path / "t"
    assert token_path({}).name == "serve.token"


def test_read_secret_follows_eagle_embed_secrets(tmp_path):
    f = tmp_path / "s.env"
    f.write_text("K=from-file\n", encoding="utf-8")
    assert read_secret("K", env={"EAGLE_EMBED_SECRETS": str(f)}) == "from-file"
    assert read_secret("K", env={"EAGLE_EMBED_SECRETS": str(tmp_path / "none.env")}) is None
    assert read_secret("K", env={"K": "env", "EAGLE_EMBED_SECRETS": str(f)}) == "env"


def test_load_with_sources_names_where_each_value_came_from(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('[embed]\ndim = 128\nmodel = "gemini-embedding-2"\n', encoding="utf-8")
    s, src = load_with_sources(env={"EAGLE_EMBED_BASE_URL": "http://gw/v1"}, path=p)
    assert src == {"provider": "default", "model": "file", "dim": "file", "base_url": "env", "api_key_env": "default"}
    assert s == load(env={"EAGLE_EMBED_BASE_URL": "http://gw/v1"}, path=p)


@pytest.mark.parametrize(
    "args",
    [("nope", "m", 1, "http://x", "K"), ("gemini", "gemini-embedding-2", 127, "http://x", "K"), ("gemini", "gemini-embedding-2", 128, "ftp://x", "K"), ("gemini", "gemini-embedding-2", 128, "http://x", "k")],
)
def test_validate_embed_applies_the_rules_of_load(args):
    with pytest.raises(ConfigError):
        validate_embed(*args)


def test_the_config_command_still_prints_the_effective_settings_without_the_key(tmp_path, monkeypatch, capsys):
    r = rig(tmp_path, secrets=f"GEMINI_API_KEY={STORED}\n")
    for k, v in r.env.items():
        monkeypatch.setenv(k, v)
    cli.cmd_config(None, load())
    out = capsys.readouterr().out
    assert str(r.config) in out and "gemini-embedding-2" in out and "GEMINI_API_KEY is set" in out
    assert STORED not in out


# ------------------------------------------------------------------ the index button: POST /index, GET /index/status

IDLE = {"state": "idle", "total": 0, "todo": 0, "embedded": 0, "failed": 0, "removed": 0, "reason": None, "error": None, "finished_at": None}


def wait_for(r: Rig, *states: str, timeout: float = 10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        st = r.job.status()
        if st["state"] in states:
            return st
        time.sleep(0.01)
    pytest.fail(f"the index job never reached {states}: {r.job.status()}")


def with_new_images(tmp_path, n=3, **kw):
    """A rig with 5 stored images and `n` new ones in the library; the embedder holds every batch until released."""
    emb = GatedEmbedder()
    r = rig(tmp_path, emb=emb, **kw)
    emb.gated = True
    for ref in refs(n, prefix="new"):
        r.lib.add(ref)
    return r, emb


def test_index_status_is_idle_before_any_run(tmp_path):
    assert call(rig(tmp_path), "GET", "/index/status") == (200, IDLE)


def test_post_index_starts_a_run_that_reports_progress_and_ends_done(tmp_path):
    r, emb = with_new_images(tmp_path)
    status, body = call(r, "POST", "/index")
    assert status == 202 and body["state"] == "running" and body["finished_at"] is None
    assert emb.entered.wait(10)
    _, mid = call(r, "GET", "/index/status")
    assert (mid["state"], mid["total"], mid["todo"], mid["embedded"], mid["finished_at"]) == ("running", 8, 3, 0, None)
    emb.release.set()
    done = wait_for(r, "done")
    assert done == {**IDLE, "state": "done", "total": 8, "todo": 3, "embedded": 3, "finished_at": done["finished_at"]}
    assert isinstance(done["finished_at"], float) and done["finished_at"] > 0
    assert call(r, "GET", "/index/status") == (200, done)  # stays readable after the run
    assert r.store.summary() == [("gemini-embedding-2", 128, 8)]  # the new vectors are where searches look


def test_done_counts_unreadable_thumbnails_and_images_that_left_the_library(tmp_path):
    r = rig(tmp_path)
    for ref in refs(3, prefix="new"):
        r.lib.add(ref)
    r.lib.broken.add("new1")
    r.lib.remove("id0")
    assert call(r, "POST", "/index")[0] == 202
    done = wait_for(r, "done")
    assert (done["total"], done["todo"], done["embedded"], done["failed"], done["removed"]) == (7, 3, 2, 1, 1)


def test_a_post_while_a_run_goes_is_409_running_and_starts_no_second_run(tmp_path):
    r, emb = with_new_images(tmp_path)
    assert call(r, "POST", "/index")[0] == 202
    assert emb.entered.wait(10)
    status, body = call(r, "POST", "/index")
    assert status == 409 and body["state"] == "running" and set(body) == {"error", "state"} and body["error"]
    assert call(r, "GET", "/index/status")[1]["state"] == "running"  # the first run is untouched
    emb.release.set()
    wait_for(r, "done")
    assert emb.image_calls == [5, 3]  # the setup sync, then one run: the 409 did not embed anything


def test_a_post_after_a_finished_run_starts_a_new_one(tmp_path):
    r = rig(tmp_path)
    r.lib.add(refs(1, prefix="a")[0])
    assert call(r, "POST", "/index")[0] == 202
    first = wait_for(r, "done")
    r.lib.add(refs(1, prefix="b")[0])
    status, body = call(r, "POST", "/index")
    assert status == 202 and body["state"] == "running" and body["embedded"] == 0 and body["finished_at"] is None  # not the old result
    second = wait_for(r, "done")
    assert (second["total"], second["todo"], second["embedded"]) == (7, 1, 1)
    assert second["finished_at"] >= first["finished_at"]
    assert set(r.store.known()) >= {"a0", "b0"}


def test_a_post_is_409_busy_while_another_process_holds_the_lock_and_works_once_it_is_free(tmp_path):
    r = rig(tmp_path)
    r.lib.add(refs(1, prefix="new")[0])
    with one_index_at_a_time(r.db):  # the command line or the watcher
        status, body = call(r, "POST", "/index")
        assert status == 409 and body["state"] == "busy" and set(body) == {"error", "state"} and body["error"]
        assert call(r, "GET", "/index/status")[1]["state"] == "busy"
        assert "new0" not in r.store.known()
    assert call(r, "POST", "/index")[0] == 202
    assert wait_for(r, "done")["embedded"] == 1
    assert "new0" in r.store.known()


def test_a_run_fails_with_reason_eagle_when_eagles_api_does_not_answer_and_the_next_run_recovers(tmp_path):
    r = rig(tmp_path, lib=FlakyLibrary(refs(5)))
    r.lib.error = LibraryUnavailable("cannot reach http://localhost:41595")
    assert call(r, "POST", "/index")[0] == 202
    st = wait_for(r, "failed")
    assert (st["reason"], st["error"]) == ("eagle", "cannot reach http://localhost:41595")
    assert isinstance(st["finished_at"], float)
    assert call(r, "GET", "/index/status") == (200, st)  # readable until the next run starts
    r.lib.error = None
    assert call(r, "POST", "/index")[0] == 202  # a failed run does not block the next one
    done = wait_for(r, "done")
    assert done["reason"] is None and done["error"] is None


def test_a_run_fails_with_reason_embedder_and_keeps_what_was_stored(tmp_path):
    r = rig(tmp_path)
    for ref in refs(3, prefix="new"):
        r.lib.add(ref)
    r.svc.embedder.fail_on_call = len(r.svc.embedder.image_calls) + 1
    assert call(r, "POST", "/index")[0] == 202
    st = wait_for(r, "failed")
    assert (st["reason"], st["error"], st["todo"], st["embedded"]) == ("embedder", "injected failure", 3, 0)
    assert st["finished_at"] is not None


def test_any_other_failure_is_reported_as_other_releases_the_lock_and_does_not_stop_the_service(tmp_path):
    def broken_store(_path):
        raise RuntimeError("disk on fire")

    r = rig(tmp_path, job_store=broken_store)
    assert call(r, "POST", "/index")[0] == 202
    st = wait_for(r, "failed")
    assert st["reason"] == "other" and "disk on fire" in st["error"]
    with one_index_at_a_time(r.db, wait=0):  # the crashed run let go of the lock
        pass
    assert call(r, "GET", "/index/status")[0] == 200 and r.svc.handle("/health", {})[0] == 200


def test_the_run_uses_the_embedder_the_service_has_when_the_button_is_pressed(tmp_path):
    r = rig(tmp_path)
    r.lib.add(refs(1, prefix="new")[0])
    swapped = FakeEmbedder("gemini-embedding-2", 256)  # what a saved settings change swaps in
    with r.svc.lock:
        r.svc.swap(swapped)
    assert call(r, "POST", "/index")[0] == 202
    assert wait_for(r, "done")["embedded"] == 6  # every image is new for the new space
    assert swapped.total_embedded == 6 and ("gemini-embedding-2", 256, 6) in r.store.summary()


@pytest.mark.parametrize("token", [None, "", "wrong", TOKEN + "x"])
def test_index_routes_with_a_bad_token_or_host_start_nothing_and_reveal_nothing(tmp_path, token):
    r, emb = with_new_images(tmp_path)
    assert call(r, "POST", "/index", token=token)[0] == 401
    assert call(r, "GET", "/index/status", token=token)[0] == 401
    assert call(r, "POST", "/index", host="evil.example")[0] == 403
    assert call(r, "GET", "/index/status", host="evil.example")[0] == 403
    assert r.job.status() == IDLE and emb.image_calls == [5]  # no run, no embedding call


def test_index_routes_accept_only_their_own_method(tmp_path):
    r = rig(tmp_path)
    assert [call(r, m, "/index")[0] for m in ("GET", "PUT", "DELETE")] == [405, 405, 405]
    assert [call(r, m, "/index/status")[0] for m in ("POST", "PUT", "DELETE")] == [405, 405, 405]
    assert r.job.status() == IDLE


@pytest.mark.parametrize("body", [b"", b"{}", b' {"x": 1} '])
def test_post_index_takes_an_empty_body_or_an_object(tmp_path, body):
    r = rig(tmp_path)
    assert call(r, "POST", "/index", body)[0] == 202
    wait_for(r, "done")


@pytest.mark.parametrize("body", [b"[]", b"nope", b'"x"', b"\xff"])
def test_post_index_with_a_body_that_is_not_an_object_is_400_and_starts_nothing(tmp_path, body):
    r = rig(tmp_path)
    assert call(r, "POST", "/index", body)[0] == 400
    assert r.job.status() == IDLE


def test_over_http_the_button_flow_is_start_then_poll_until_done(tmp_path):
    r = rig(tmp_path)
    r.lib.add(refs(1, prefix="new")[0])
    with running(r.svc) as base:
        assert api(base, "POST", "/index")[0] == 401 and api(base, "GET", "/index/status")[0] == 401
        assert r.job.status() == IDLE
        status, hdrs, body = api(base, "POST", "/index", token=TOKEN)
        assert status == 202 and body["state"] == "running" and hdrs["Access-Control-Allow-Origin"] == "*"
        wait_for(r, "done")
        status, _, body = api(base, "GET", "/index/status", token=TOKEN)
        assert status == 200 and (body["state"], body["embedded"], body["todo"]) == ("done", 1, 1)
