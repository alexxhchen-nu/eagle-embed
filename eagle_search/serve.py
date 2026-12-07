"""serve: the HTTP adapter over Searcher, for callers that are not Python (Eagle plugin, Flow Launcher, agents).

Read-only JSON, bound to loopback. See docs/DESIGN.md section 4.

  GET /health                    {"model", "dim", "vectors", "eagle"}
  GET /search?q=<text>&k=<n>     {"results": [{"id", "name", "score"}]}
  GET /like?id=<id or name part>&k=<n>        same shape; the item itself is excluded

k defaults to 20 and is capped at 100. Errors are {"error": "..."} with 400 (bad request), 404 (unknown
item or path), 409 (name matches several items, body lists them), 502 (embedding service failed),
503 (nothing indexed for the configured model). Every reply carries Access-Control-Allow-Origin: *,
which is safe only because the server never listens beyond loopback.
"""
from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .embedder import Embedder
from .library import Library
from .searcher import Searcher
from .store import Store
from .types import Ambiguous, EmbedderError, Hit, IndexEmpty, UnknownItem

DEFAULT_K = 20
MAX_K = 100

Reply = tuple[int, dict[str, Any]]


class Service:
    """Transport-independent request handling: (path, query) -> (status, JSON-able body)."""

    def __init__(self, searcher: Searcher, embedder: Embedder, store: Store, library: Library):
        self._s, self._emb, self._store, self._lib = searcher, embedder, store, library
        self._lock = threading.Lock()  # one request at a time: Store and Searcher are not thread-safe

    def handle(self, path: str, query: dict[str, list[str]]) -> Reply:
        route = {"/health": self._health, "/search": self._search, "/like": self._like}.get(path)
        if route is None:
            return 404, {"error": f"unknown path {path}"}
        try:
            with self._lock:
                return route(query)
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

    def _health(self, _q: dict[str, list[str]]) -> Reply:
        n = sum(c for m, d, c in self._store.summary() if (m, d) == (self._emb.name, self._emb.dim))
        return 200, {"model": self._emb.name, "dim": self._emb.dim, "vectors": n, "eagle": self._lib.available()}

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
        def _send(self, status: int, body: dict[str, Any] | None) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode() if body is not None else b""
            self.send_response(status)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            if body is not None:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            status, body = service.handle(u.path, urllib.parse.parse_qs(u.query))
            self._send(status, body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send(204, None)

        def _not_allowed(self) -> None:
            self._send(405, {"error": "read-only: use GET"})

        do_POST = do_PUT = do_DELETE = do_PATCH = _not_allowed

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass  # quiet: callers may poll on every keystroke

    return ThreadingHTTPServer((host, port), Handler)
