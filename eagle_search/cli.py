"""Command-line adapter: wires the real adapters together and calls Indexer and Searcher."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .embedder import GeminiEmbedder
from .indexer import Indexer
from .library import EagleApi
from .searcher import Searcher
from .store import SqliteStore
from .types import Ambiguous, EmbedderError, Hit, IndexEmpty, LibraryUnavailable, UnknownItem


def _store() -> SqliteStore:
    return SqliteStore(Path(os.environ.get("EAGLE_EMBED_DB", r"D:\Eagle\embeddings.db")))


def _print(hits: list[Hit]) -> None:
    for h in hits:
        print(f"{h.score:.3f}  {h.name}  eagle://item/{h.id}")


def cmd_index(args: argparse.Namespace) -> None:
    lib = EagleApi(os.environ.get("EAGLE_API", "http://localhost:41595"))
    Indexer(lib, GeminiEmbedder(), _store()).sync(
        limit=args.limit,
        log=lambda s: print(s, flush=True),
        warn=lambda s: print(s, file=sys.stderr),
    )


def cmd_search(args: argparse.Namespace) -> None:
    _print(Searcher(GeminiEmbedder(), _store()).text(args.query, args.k))


def cmd_like(args: argparse.Namespace) -> None:
    s = Searcher(GeminiEmbedder(), _store())
    try:
        id_, name = s.resolve(args.ref)
    except Ambiguous as e:
        sys.exit(f"{len(e.names)} items match {args.ref!r}: " + ", ".join(e.names[:8]))
    print(f"similar to: {name}")
    _print(s.similar(id_, args.k))


def cmd_stats(_args: argparse.Namespace) -> None:
    st = _store()
    n = sum(c for _, _, c in st.summary())
    print(f"{st.path}  {st.path.stat().st_size / 1e6:.1f} MB  {n} vectors  {st.summary()}")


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
    args = p.parse_args()
    try:
        args.f(args)
    except (EmbedderError, LibraryUnavailable, IndexEmpty, UnknownItem) as e:
        sys.exit(str(e) or type(e).__name__)
