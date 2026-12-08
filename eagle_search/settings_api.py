"""Settings API: read and write the [embed] configuration through `serve`, so the Eagle plugin can offer a form,
and start the index run its button asks for.

The config file stays the single source of truth: this module reads it exactly as `config.load` does and
writes the same file (see docs/DESIGN.md section 4 for the routes, the token and the threat model).

  GET  /config          the settings in effect, where each came from, which are locked by environment variables
  PUT  /config          validate, write config.toml [embed] and the key to secrets.env, hot-reload
  POST /config/test     live self-test of a candidate configuration; saves nothing
  POST /config/reload   re-read config.toml and the environment (for edits made by hand), hot-reload
  POST /index           start one background index run (see index_job.py): 202 with the status, or 409
                        when a run already goes here ("running") or another process holds the lock ("busy")
  GET  /index/status    the status of the current or last run: state, total, todo, embedded, failed, removed, reason, error

Every route needs the header `X-Embed-Token` (contents of serve.token) and a loopback `Host` header.
A key typed into the form goes to secrets.env as NAME=value and is never returned, logged or put in config.toml.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import tempfile
import threading
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from .check import run_check
from .config import (
    EMBED_ENV,
    MODEL_DIMS,
    PROVIDER_DEFAULTS,
    ConfigError,
    EmbedSettings,
    Settings,
    config_path,
    load_with_sources,
    read_secret,
    secrets_path,
    validate_embed,
)
from .embedder import Embedder, make_embedder
from .store import Store
from .types import EmbedderError

MAX_BODY = 64 * 1024
ROUTES = {
    "/config": ("GET", "PUT"),
    "/config/test": ("POST",),
    "/config/reload": ("POST",),
    "/index": ("POST",),
    "/index/status": ("GET",),
}

Reply = tuple[int, dict[str, Any]]
Factory = Callable[[EmbedSettings, str | None], Embedder]

_HOST = re.compile(r"(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?", re.I)
# What can be written to secrets.env as NAME=value without being altered by quoting, comments or expansion.
_KEY_CHARS = re.compile(r"[\x21-\x7e]{1,4096}")
_KEY_FORBIDDEN = set("\"'`\\#$")


class BodyTooLarge(Exception):
    """Raised by a transport's body reader when the request body exceeds MAX_BODY."""


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Runtime(Protocol):
    """What the running service lends to this API (implemented by serve.Service)."""

    lock: threading.Lock
    embedder: Embedder
    store: Store

    def swap(self, embedder: Embedder) -> None: ...

    # (started, status): started is False when a run already goes here or another process holds the index lock
    def start_index(self) -> tuple[bool, dict[str, Any]]: ...

    def index_status(self) -> dict[str, Any]: ...


def count_vectors(store: Store, emb: Embedder) -> int:
    return sum(c for m, d, c in store.summary() if (m, d) == (emb.name, emb.dim))


def ensure_token(path: Path) -> str:
    """The access token stored at `path`; created (64 hex chars) when the file is missing or empty."""
    try:
        token = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        token = ""
    if token:
        return token
    token = secrets.token_hex(32)
    _atomic_write(path, (token + "\n").encode())
    return token


def _atomic_write(path: Path, data: bytes) -> None:
    real = Path(os.path.realpath(path))  # a symlinked file is edited in place, not replaced by a regular file
    real.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=real.parent, prefix=real.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, real)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read_text(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return ""


def _toml_str(s: str) -> str:
    out = []
    for ch in s:
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _toml_value(v: str | int) -> str:
    return str(v) if isinstance(v, int) else _toml_str(v)


_EMBED_HEADER = re.compile(r"^\s*\[\s*embed\s*\]\s*(#.*)?$")
_ANY_HEADER = re.compile(r"^\s*\[")
_ASSIGNMENT = re.compile(r"^\s*[A-Za-z0-9_\-\"']+\s*=")


def edit_embed_section(text: str, values: Mapping[str, str | int]) -> str:
    """`text` with the given [embed] keys set. Everything else is kept byte for byte: other sections,
    comments, blank lines, line endings, and the inline comment after each replaced value."""
    if not values:
        return text
    eol = "\r\n" if "\r\n" in text else "\n"
    parts = text.split("\n")
    lines = [p + "\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])
    head = next((i for i, ln in enumerate(lines) if _EMBED_HEADER.match(ln.rstrip("\r\n"))), None)
    if head is None:
        out = text
        if out and not out.endswith("\n"):
            out += eol
        if out.strip() and not out.endswith(("\n\n", "\r\n\r\n")):
            out += eol  # a blank line before the new table
        body = "".join(f"{k} = {_toml_value(v)}{eol}" for k, v in values.items())
        return out + f"[embed]{eol}" + body
    end = next((i for i in range(head + 1, len(lines)) if _ANY_HEADER.match(lines[i])), len(lines))
    missing = dict(values)
    for i in range(head + 1, end):
        body = lines[i].rstrip("\r\n")
        tail_eol = lines[i][len(body):]
        for key in list(missing):
            if not re.match(rf"^\s*{re.escape(key)}\s*=", body):
                continue
            m = re.match(
                rf"""^(\s*{re.escape(key)}\s*=\s*)(?:"(?:[^"\\]|\\.)*"|'[^']*'|[^\s#]+)(\s*(?:#.*)?)$""", body
            )
            lines[i] = (m.group(1) if m else f"{key} = ") + _toml_value(missing.pop(key)) + (m.group(2) if m else "") + tail_eol
            break
    if missing:
        anchor = max((i for i in range(head + 1, end) if _ASSIGNMENT.match(lines[i])), default=head)
        if not lines[anchor].endswith("\n"):
            lines[anchor] += eol
        lines[anchor + 1 : anchor + 1] = [f"{k} = {_toml_value(v)}{eol}" for k, v in missing.items()]
    return "".join(lines)


def edit_secret(text: str, name: str, value: str) -> str:
    """`text` (a secrets.env) with `NAME=value` set: the first existing line is replaced, else one is appended."""
    cr = "\r" if "\r\n" in text else ""
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if ln.startswith(name + "="):
            lines[i] = f"{name}={value}" + ("\r" if ln.endswith("\r") else "")
            break
    else:
        entry = f"{name}={value}{cr}"
        if lines[-1] == "":
            lines[-1:] = [entry, ""]
        else:
            lines.append(entry)
    out = "\n".join(lines)
    return out if out.endswith("\n") else out + "\n"


class SettingsApi:
    def __init__(self, token: str, env: Mapping[str, str] | None = None, factory: Factory = make_embedder):
        if not token:
            raise ValueError("an empty access token would let anyone in")
        self._token = token.encode()
        self._env = os.environ if env is None else env
        self._factory = factory

    @staticmethod
    def owns(path: str) -> bool:
        return path in ROUTES

    # ---------------------------------------------------------------- request entry

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        read_body: Callable[[], bytes],
        rt: Runtime,
    ) -> Reply:
        allowed = ROUTES[path]
        if method not in allowed:
            return 405, {"error": f"{path}: use {' or '.join(allowed)}"}
        h = {k.lower(): v for k, v in headers.items()}
        if not _HOST.fullmatch(h.get("host", "")):
            return 403, {"error": "Host must be 127.0.0.1, localhost or [::1]"}
        if not hmac.compare_digest(h.get("x-embed-token", "").encode(), self._token):
            return 401, {"error": "missing or wrong X-Embed-Token (the token is in serve.token)"}
        try:
            if path == "/index/status":
                return 200, rt.index_status()
            if path == "/index":
                return self._index(read_body, rt)
            if path == "/config/reload":
                return self._reload(rt)
            if method == "GET":
                return self._get(rt)
            body = self._json(read_body)
            return self._test(body) if path == "/config/test" else self._put(body, rt)
        except ApiError as e:
            return e.status, {"error": str(e)}
        except BodyTooLarge:
            return 413, {"error": f"body is larger than {MAX_BODY // 1024} KB"}
        except ConfigError as e:  # the file or environment on the server is unusable, not the request
            return 500, {"error": str(e)}

    # ---------------------------------------------------------------- parsing

    @staticmethod
    def _json(read_body: Callable[[], bytes]) -> dict[str, Any]:
        try:
            data = json.loads(read_body().decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ApiError(400, "body must be a JSON object") from None
        if not isinstance(data, dict):
            raise ApiError(400, "body must be a JSON object")
        return data

    @staticmethod
    def _candidate(body: dict[str, Any]) -> tuple[EmbedSettings, str | None]:
        """The settings in the request, validated by the rules of config.load, and the key typed with them."""
        if set(body) - {"embed", "api_key"}:
            raise ApiError(400, 'only "embed" and "api_key" are accepted')
        embed = body.get("embed")
        if not isinstance(embed, dict):
            raise ApiError(400, '"embed" must be an object with provider, model, dim, base_url, api_key_env')
        if set(embed) != set(EMBED_ENV):
            raise ApiError(400, f'"embed" must have exactly: {", ".join(EMBED_ENV)}')
        dim = embed["dim"]
        if isinstance(dim, bool) or not isinstance(dim, int):
            raise ApiError(400, f"dim must be an integer, got {dim!r}")
        text = {k: embed[k] for k in EMBED_ENV if k != "dim"}
        if not all(isinstance(v, str) for v in text.values()):
            raise ApiError(400, "provider, model, base_url and api_key_env must be strings")
        try:
            cfg = validate_embed(text["provider"].strip(), text["model"].strip(), dim, text["base_url"].strip(), text["api_key_env"].strip())
        except ConfigError as e:
            raise ApiError(400, str(e)) from None
        key = body.get("api_key")
        if key is None:
            return cfg, None
        if not isinstance(key, str):
            raise ApiError(400, "api_key must be a string")
        key = key.strip()
        if not key:
            return cfg, None
        if not _KEY_CHARS.fullmatch(key) or _KEY_FORBIDDEN & set(key):
            raise ApiError(400, "api_key has characters that secrets.env cannot hold (spaces, quotes, # $ \\ or non-ASCII); put it in the environment instead")
        return cfg, key

    # ---------------------------------------------------------------- state

    def _current(self) -> tuple[Settings, dict[str, str]]:
        return load_with_sources(self._env, config_path(self._env))

    def _snapshot(self, emb: Embedder, store: Store, settings: Settings, sources: dict[str, str]) -> dict[str, Any]:
        e = settings.embed
        return {
            "embed": {k: getattr(e, k) for k in EMBED_ENV},
            "key_present": read_secret(e.api_key_env, self._env, secrets_path(self._env)) is not None,
            "sources": sources,
            "locked": [f for f in EMBED_ENV if sources[f] == "env"],
            "catalog": {
                p: {
                    "defaults": dict(d),
                    "models": {m: list(lim) for (pp, m), lim in MODEL_DIMS.items() if pp == p},
                }
                for p, d in PROVIDER_DEFAULTS.items()
            },
            "config_path": str(config_path(self._env).expanduser().absolute()),
            "secrets_path": str(secrets_path(self._env).expanduser().absolute()),
            "running": {"model": emb.name, "dim": emb.dim},
            "vectors": count_vectors(store, emb),
        }

    def _get(self, rt: Runtime) -> Reply:
        with rt.lock:
            settings, sources = self._current()
            return 200, self._snapshot(rt.embedder, rt.store, settings, sources)

    def _apply(self, rt: Runtime) -> Reply:
        """Build the embedder the files and environment now describe, make it the running one, describe it."""
        settings, sources = self._current()
        try:
            emb = self._factory(settings.embed, None)
        except EmbedderError as e:
            raise ApiError(500, f"settings saved, but the running service could not use them: {e}") from None
        rt.swap(emb)
        body = self._snapshot(emb, rt.store, settings, sources)
        body["reindex_needed"] = body["vectors"] == 0
        return 200, body

    def _reload(self, rt: Runtime) -> Reply:
        with rt.lock:
            return self._apply(rt)

    def _index(self, read_body: Callable[[], bytes], rt: Runtime) -> Reply:
        raw = read_body()
        if raw.strip():  # no body is the usual call; a body, if any, must be an object ({})
            self._json(lambda: raw)
        started, status = rt.start_index()
        if started:
            return 202, status
        if status["state"] == "running":
            return 409, {"error": "an index run is already going; watch it with GET /index/status", "state": "running"}
        return 409, {"error": "another process (the command line or the watcher) is indexing; try again when it is done", "state": "busy"}

    # ---------------------------------------------------------------- write

    def _put(self, body: dict[str, Any], rt: Runtime) -> Reply:
        cfg, key = self._candidate(body)
        with rt.lock:
            settings, sources = self._current()
            cur = settings.embed
            held = [f for f in EMBED_ENV if sources[f] == "env"]
            clash = [f for f in held if getattr(cfg, f) != getattr(cur, f)]
            if clash:
                names = ", ".join(EMBED_ENV[f] for f in clash)
                raise ApiError(409, f"{names} is set in the environment of the running service and overrides the config file; remove it to change {', '.join(clash)} here")
            values = {f: getattr(cfg, f) for f in EMBED_ENV if f not in held}
            cpath, spath = config_path(self._env), secrets_path(self._env)
            old = _read_text(cpath)
            new = edit_embed_section(old, values)
            self._verify(cpath, old, new, values)
            try:
                if key:  # first: a failure here leaves the config untouched
                    _atomic_write(spath, edit_secret(_read_text(spath), cfg.api_key_env, key).encode("utf-8"))
                if new != old:
                    _atomic_write(cpath, new.encode("utf-8"))
            except OSError as e:
                raise ApiError(500, f"cannot write settings: {e.strerror or type(e).__name__} ({e.filename})") from None
            return self._apply(rt)

    @staticmethod
    def _verify(path: Path, old: str, new: str, values: Mapping[str, str | int]) -> None:
        """The edited text must parse, hold the new values, and differ from the old only in [embed]."""
        if new == old:
            return
        try:
            before, after = tomllib.loads(old), tomllib.loads(new)
        except tomllib.TOMLDecodeError as e:
            raise ApiError(500, f"{path} cannot be edited safely ({e}); edit it by hand") from None
        if after != {**before, "embed": {**before.get("embed", {}), **values}}:
            raise ApiError(500, f"{path} cannot be edited safely (its [embed] section is not a plain table); edit it by hand")

    # ---------------------------------------------------------------- test

    def _test(self, body: dict[str, Any]) -> Reply:
        cfg, typed = self._candidate(body)
        stored = read_secret(cfg.api_key_env, self._env, secrets_path(self._env))
        key = typed or stored
        try:
            result = run_check(self._factory(cfg, key))
            ok, lines = result.ok, result.lines
        except EmbedderError as e:
            ok, lines = False, [f"FAIL {e}"]
        except Exception as e:  # a gateway that answers in another shape: report it, do not drop the connection
            ok, lines = False, [f"FAIL unexpected response from {cfg.base_url}: {type(e).__name__}: {e}"]
        for secret in {s for s in (typed, stored) if s}:
            lines = [ln.replace(secret, "***") for ln in lines]
        return 200, {"ok": ok, "lines": lines}
