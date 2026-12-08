"""serve: the HTTP adapter over Searcher, for callers that are not Python (Eagle plugin, Flow Launcher, agents).

JSON, bound to loopback. See docs/DESIGN.md section 4.

  GET /health                    {"model", "dim", "vectors", "eagle"}
  GET /search?q=<text>&k=<n>     {"results": [{"id", "name", "score"}]}
  GET /like?id=<id or name part>&k=<n>        same shape; the item itself is excluded

k defaults to 20 and is capped at 100. Errors are {"error": "..."} with 400 (bad request), 404 (unknown
item or path), 409 (name matches several items, body lists them), 502 (embedding service failed),
503 (nothing indexed for the configured model). Every reply carries Access-Control-Allow-Origin: *.
Those three routes are read-only and need no token.

The settings routes (/config, /config/test, /config/reload; see settings_api.py) change what the service
embeds with and where a key is stored. Because any web page can reach loopback, they require the
X-Embed-Token header and a loopback Host header; without a SettingsApi the service has no such routes.

  POST /index                    start one background index run: 202 with the status, 409 when one already goes
                                 ("running") or another process holds the index lock ("busy")
  GET  /index/status             {"state", "total", "todo", "embedded", "failed", "removed", "reason", "error", "finished_at"}

The index routes sit behind the same token and Host checks. The run is an IndexJob (index_job.py) with its own
store connection and the service's current embedder; searches keep working while it runs and see its vectors
as soon as a batch is committed. A service built without an IndexJob answers 404 on them.
"""
from __future__ import annotations

import json
import threading
import urllib.parse
from collections.abc import Callable, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .embedder import Embedder
from .index_job import IndexJob
from .library import Library
from .searcher import Searcher
from .settings_api import MAX_BODY, ApiError, BodyTooLarge, SettingsApi, count_vectors
from .store import Store
from .types import Ambiguous, EmbedderError, Hit, IndexEmpty, UnknownItem

DEFAULT_K = 20
MAX_K = 100
DISCARD_MAX = 1024 * 1024  # an unread body bigger than this is not drained; the connection is just closed

Reply = tuple[int, dict[str, Any]]


class Service:
    """Transport-independent request handling: (path, query) -> (status, JSON-able body)."""

    def __init__(
        self,
        searcher: Searcher,
        embedder: Embedder,
        store: Store,
        library: Library,
        settings: SettingsApi | None = None,
        index: IndexJob | None = None,
    ):
        self._s, self.embedder, self.store, self._lib = searcher, embedder, store, library
        self._api, self._job = settings, index
        self.lock = threading.Lock()  # one request at a time: Store and Searcher are not thread-safe

    def swap(self, embedder: Embedder) -> None:
        """Make `embedder` the one searches use. The caller holds `lock`."""
        self.embedder = embedder
        self._s = Searcher(embedder, self.store)

    def _index_job(self) -> IndexJob:
        if self._job is None:
            raise ApiError(404, "this service was started without indexing")
        return self._job

    def start_index(self) -> tuple[bool, dict[str, Any]]:
        """Start the background index run with the embedder searches use now. Takes no lock: the run has its own store."""
        return self._index_job().start(self.embedder)

    def index_status(self) -> dict[str, Any]:
        return self._index_job().status()

    def owns(self, path: str) -> bool:
        return self._api is not None and self._api.owns(path)

    def admin(self, method: str, path: str, headers: Mapping[str, str], read_body: Callable[[], bytes]) -> Reply:
        """A settings route. `read_body` returns the request body, or raises BodyTooLarge."""
        assert self._api is not None
        return self._api.handle(method, path, headers, read_body, self)

    def handle(self, path: str, query: dict[str, list[str]]) -> Reply:
        route = {"/health": self._health, "/search": self._search, "/like": self._like}.get(path)
        if route is None:
            return 404, {"error": f"unknown path {path}"}
        try:
            # Asking Eagle can be slow when Eagle is busy or gone. That wait must never hold the lock, or every search queues behind it.
            eagle = self._lib.available() if path == "/health" else None
            with self.lock:
                return route(query) if eagle is None else self._health(query, eagle)
        except IndexEmpty as e:
            return 503, {"error": str(e)}
        except EmbedderError as e:
            return 502, {"error": str(e)}
        except UnknownItem as e:
            return 404, {"error": str(e)}
        except Ambiguous as e:
            return 409, {"error": str(e), "matches": e.names}
        except ValueError as e:
            return 400, {"error": str(e)}

    def _health(self, _q: dict[str, list[str]], eagle: bool = False) -> Reply:
        emb = self.embedder
        return 200, {"model": emb.name, "dim": emb.dim, "vectors": count_vectors(self.store, emb), "eagle": eagle}

    @staticmethod
    def _one(q: dict[str, list[str]], key: str) -> str:
        v = (q.get(key) or [""])[0].strip()
        if not v:
            raise ValueError(f"missing parameter {key!r}")
        return v

    @staticmethod
    def _k(q: dict[str, list[str]]) -> int:
        raw = (q.get("k") or [str(DEFAULT_K)])[0]
        try:
            k = int(raw)
        except ValueError:
            raise ValueError(f"k must be an integer, got {raw!r}") from None
        if k < 1:
            raise ValueError("k must be at least 1")
        return min(k, MAX_K)

    @staticmethod
    def _body(hits: list[Hit]) -> Reply:
        return 200, {"results": [{"id": h.id, "name": h.name, "score": round(h.score, 6)} for h in hits]}

    def _search(self, q: dict[str, list[str]]) -> Reply:
        text, k = self._one(q, "q"), self._k(q)
        return self._body(self._s.text(text, k))

    def _like(self, q: dict[str, list[str]]) -> Reply:
        ref, k = self._one(q, "id"), self._k(q)
        id_, _name = self._s.resolve(ref)
        return self._body(self._s.similar(id_, k))


def make_server(service: Service, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        timeout = 30  # a client that stops sending must not hold a thread forever

        def _send(self, status: int, body: dict[str, Any] | None) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode() if body is not None else b""
            self.send_response(status)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Embed-Token")
            self.send_header("Cache-Control", "no-store")
            if body is not None:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _declared(self) -> int:
            try:
                return max(0, int(self.headers.get("Content-Length") or 0))
            except ValueError:
                return 0

        def _discard(self, n: int) -> None:
            # Closing a socket that still holds unread request bytes resets the connection and the client
            # may lose the reply, so drain what the client declared (bounded) before answering.
            n = min(n, DISCARD_MAX)
            while n > 0:
                chunk = self.rfile.read(min(n, 65536))
                if not chunk:
                    return
                n -= len(chunk)

        def _admin(self, method: str, path: str) -> None:
            left = self._declared()

            def read_body() -> bytes:
                nonlocal left
                if left > MAX_BODY:
                    raise BodyTooLarge
                n, left = left, 0
                return self.rfile.read(n)

            status, body = service.admin(method, path, self.headers, read_body)
            self._discard(left)
            self._send(status, body)

        def do_GET(self) -> None:  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            if service.owns(u.path):
                return self._admin("GET", u.path)
            status, body = service.handle(u.path, urllib.parse.parse_qs(u.query))
            self._send(status, body)

        def _write(self, method: str) -> None:
            path = urllib.parse.urlsplit(self.path).path
            if service.owns(path):
                self._admin(method, path)
            else:
                self._not_allowed()

        def do_POST(self) -> None:  # noqa: N802
            self._write("POST")

        def do_PUT(self) -> None:  # noqa: N802
            self._write("PUT")

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send(204, None)

        def _not_allowed(self) -> None:
            self._discard(self._declared())
            self._send(405, {"error": "read-only: use GET"})

        do_DELETE = do_PATCH = _not_allowed

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass  # quiet: callers may poll on every keystroke, and requests must never be logged (they carry keys)

    return ThreadingHTTPServer((host, port), Handler)
