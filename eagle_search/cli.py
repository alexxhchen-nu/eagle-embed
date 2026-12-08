"""Command-line adapter: reads the settings, wires the real adapters together, calls the modules."""
from __future__ import annotations

import argparse
import contextlib
import sys
import time
from pathlib import Path
from typing import IO

from .check import run_check
from .config import ConfigError, Settings, config_path, load, read_secret, secrets_path, token_path
from .embedder import make_embedder
from .indexer import Indexer
from .library import EagleApi
from .searcher import Searcher
from .serve import Service, make_server
from .settings_api import SettingsApi, ensure_token
from .store import SqliteStore
from .types import Ambiguous, EmbedderError, Hit, IndexEmpty, LibraryUnavailable, UnknownItem


def _print(hits: list[Hit]) -> None:
    for h in hits:
        print(f"{h.score:.3f}  {h.name}  eagle://item/{h.id}")


def _lock(f: IO[bytes]) -> None:
    """Take an exclusive lock on the open file without waiting; raises OSError when someone else holds it."""
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextlib.contextmanager
def one_index_at_a_time(db: Path, wait: float = 1200):
    """Indexing has three doorbells now (the library watcher, the logon and wake-up catch-up, you by hand),
    and two syncs against one store must never overlap. The later one waits for the earlier one, which leaves it
    nothing to do. The lock lives next to the database and is released when the process ends, even if it crashes."""
    end, told = time.monotonic() + wait, False
    with open(Path(db).with_name(Path(db).name + ".lock"), "a+b") as f:
        while True:
            try:
                _lock(f)
                break
            except OSError:
                if time.monotonic() >= end:
                    sys.exit("another index run is still going; gave up waiting for it")
                if not told:
                    print("another index run is going; waiting for it to finish", flush=True)
                    told = True
                time.sleep(min(2, max(0.05, end - time.monotonic())))
        yield


def cmd_index(args: argparse.Namespace, cfg: Settings) -> None:
    with one_index_at_a_time(cfg.db_path):
        Indexer(EagleApi(cfg.eagle_url), make_embedder(cfg.embed), SqliteStore(cfg.db_path)).sync(
            limit=args.limit,
            log=lambda s: print(s, flush=True),
            warn=lambda s: print(s, file=sys.stderr),
        )


def cmd_search(args: argparse.Namespace, cfg: Settings) -> None:
    _print(Searcher(make_embedder(cfg.embed), SqliteStore(cfg.db_path)).text(args.query, args.k))


def cmd_like(args: argparse.Namespace, cfg: Settings) -> None:
    s = Searcher(make_embedder(cfg.embed), SqliteStore(cfg.db_path))
    try:
        id_, name = s.resolve(args.ref)
    except Ambiguous as e:
        sys.exit(f"{len(e.names)} items match {args.ref!r}: " + ", ".join(e.names[:8]))
    print(f"similar to: {name}")
    _print(s.similar(id_, args.k))


def cmd_stats(_args: argparse.Namespace, cfg: Settings) -> None:
    st = SqliteStore(cfg.db_path)
    n = sum(c for _, _, c in st.summary())
    print(f"{st.path}  {st.path.stat().st_size / 1e6:.1f} MB  {n} vectors  {st.summary()}")


def cmd_config(_args: argparse.Namespace, cfg: Settings) -> None:
    e = cfg.embed
    key = "set" if read_secret(e.api_key_env) else "MISSING"
    path = config_path()
    print(f"config file : {path}  ({'found' if path.exists() else 'not present, using defaults'})")
    print(f"provider    : {e.provider}")
    print(f"model       : {e.model}")
    print(f"dim         : {e.dim}")
    print(f"base url    : {e.base_url}")
    print(f"api key     : {e.api_key_env} is {key}  (read from the environment or {secrets_path()})")
    print(f"store       : {cfg.db_path}")
    print(f"eagle api   : {cfg.eagle_url}")
    print(f"serve       : http://{cfg.host}:{cfg.port}")


def cmd_check(_args: argparse.Namespace, cfg: Settings) -> None:
    result = run_check(make_embedder(cfg.embed))
    print("\n".join(result.lines))
    if not result.ok:
        sys.exit("check failed")


def cmd_serve(args: argparse.Namespace, cfg: Settings) -> None:
    emb = make_embedder(cfg.embed)
    store = SqliteStore(cfg.db_path)
    tokens = token_path()
    service = Service(Searcher(emb, store), emb, store, EagleApi(cfg.eagle_url), SettingsApi(ensure_token(tokens)))
    port = args.port or cfg.port
    try:
        server = make_server(service, cfg.host, port)
    except OSError as e:
        sys.exit(f"cannot listen on {cfg.host}:{port}: {e}. Is serve already running?")
    print(f"serving {emb.name} @ {emb.dim} on http://{cfg.host}:{port}  (Ctrl+C to stop)", flush=True)
    print(f"settings routes need the token in {tokens}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main() -> None:
    p = argparse.ArgumentParser(prog="eagle_embed", description="Semantic search for an Eagle library.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("index", help="embed new or changed images")
    a.add_argument("--limit", type=int, default=0)
    a.set_defaults(f=cmd_index)
    a = sub.add_parser("search", help="find images matching a sentence")
    a.add_argument("query")
    a.add_argument("-k", type=int, default=20)
    a.set_defaults(f=cmd_search)
    a = sub.add_parser("like", help="find images similar to one image")
    a.add_argument("ref", help="item id, or part of exactly one name")
    a.add_argument("-k", type=int, default=20)
    a.set_defaults(f=cmd_like)
    a = sub.add_parser("stats", help="show the vector store")
    a.set_defaults(f=cmd_stats)
    a = sub.add_parser("config", help="show the effective settings (never prints keys)")
    a.set_defaults(f=cmd_config)
    a = sub.add_parser("check", help="live self-test of the embedding provider, model and key")
    a.set_defaults(f=cmd_check)
    a = sub.add_parser("serve", help="run the local HTTP interface for plugins and agents")
    a.add_argument("--port", type=int, default=0)
    a.set_defaults(f=cmd_serve)
    args = p.parse_args()
    try:
        args.f(args, load())
    except (ConfigError, EmbedderError, LibraryUnavailable, IndexEmpty, UnknownItem) as e:
        sys.exit(str(e) or type(e).__name__)
