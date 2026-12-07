# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow"]
# ///
"""Semantic search for an Eagle library with Gemini Embedding 2.

  uv run --script eagle_embed.py index              # embed new/changed images
  uv run --script eagle_embed.py search "retro hand-drawn poster" [-k 20]
  uv run --script eagle_embed.py like <item id | name part> [-k 20]
  uv run --script eagle_embed.py stats

Vectors live in one SQLite file (float32 BLOB, L2-normalised); search is an exact
brute-force dot product, so results do not depend on where the file is stored.
Query text gets the documented "task: search result | query:" prefix; images are
embedded without any prefix (Google advises against prefixing multimodal input).
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

MODEL = "gemini-embedding-2"
DIM = 1536
EAGLE = os.environ.get("EAGLE_API", "http://localhost:41595")
DB_PATH = Path(os.environ.get("EAGLE_EMBED_DB", r"D:\Eagle\embeddings.db"))
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "gif"}
BATCH = 16
MAX_SIDE = 1024


def api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        f = Path.home() / ".config/mise/secrets.env"
        if f.exists():
            m = re.search(r"^GEMINI_API_KEY=(.*)$", f.read_text(encoding="utf-8"), re.M)
            key = m.group(1).strip().strip("\"'") if m else ""
    if not key or "PASTE_YOUR_KEY" in key:
        sys.exit("GEMINI_API_KEY missing: set it in ~/.config/mise/secrets.env")
    return key


def http_json(url: str, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None, retries: int = 6) -> dict[str, Any]:
    data = json.dumps(body).encode() if body is not None else None
    hdr = {"Content-Type": "application/json", **(headers or {})}
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=hdr)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:400]
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(min(2 ** attempt * 2, 60))
                continue
            raise SystemExit(f"HTTP {e.code} from {url.split('?')[0]}: {msg}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise SystemExit(f"network error: {e}")
    raise SystemExit("unreachable")


def embed_batch(contents: list[dict[str, Any]]) -> list[np.ndarray]:
    reqs = [
        {"model": f"models/{MODEL}", "content": c, "output_dimensionality": DIM}
        for c in contents
    ]
    out = http_json(
        f"{GEMINI}/models/{MODEL}:batchEmbedContents",
        {"requests": reqs},
        {"x-goog-api-key": api_key()},
    )
    embs = out.get("embeddings", [])
    if len(embs) != len(contents):
        raise SystemExit(f"expected {len(contents)} embeddings, got {len(embs)}")
    vecs = []
    for e in embs:
        v = np.asarray(e["values"], dtype=np.float32)
        n = np.linalg.norm(v)
        vecs.append(v / n if n else v)  # API already normalises; this keeps it exact
    return vecs


def eagle_items() -> list[dict[str, Any]]:
    r = http_json(f"{EAGLE}/api/item/list?limit=1000000")
    return r["data"]


def thumb_path(item_id: str) -> Path:
    r = http_json(f"{EAGLE}/api/item/thumbnail?id={urllib.parse.quote(item_id)}")
    p = Path(r["data"])
    # Eagle returns non-ASCII file names percent-encoded
    return p if p.exists() else Path(urllib.parse.unquote(r["data"]))


def image_part(path: Path) -> dict[str, Any]:
    with Image.open(path) as im:
        im.seek(0)
        im = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
        if im.mode == "RGBA":
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[3])
            im = bg
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
    return {"parts": [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}]}


def db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute(
        """CREATE TABLE IF NOT EXISTS vec(
             id TEXT PRIMARY KEY, name TEXT, ext TEXT, sig TEXT,
             model TEXT, dim INTEGER, v BLOB NOT NULL)"""
    )
    if "mtime" in {r[1] for r in c.execute("PRAGMA table_info(vec)")}:
        c.execute("ALTER TABLE vec RENAME COLUMN mtime TO sig")  # v1 stored modificationTime here
    return c


def item_sig(i: dict[str, Any]) -> str:
    """Identity of the image content. Not modificationTime: tag/rename edits bump that."""
    return f"{i.get('size')}:{i.get('width')}x{i.get('height')}"


def cmd_index(args) -> None:
    c = db()
    have = {r[0]: (r[1], r[2], r[3]) for r in c.execute("SELECT id, sig, model, dim FROM vec")}
    items = [
        i for i in eagle_items()
        if not i.get("isDeleted") and i.get("ext", "").lower() in IMAGE_EXTS
    ]
    # v1 rows hold a modificationTime instead of a signature: adopt the current one
    c.executemany(
        "UPDATE vec SET sig=? WHERE id=?",
        [(item_sig(i), i["id"]) for i in items if i["id"] in have and ":" not in str(have[i["id"]][0])],
    )
    c.executemany("UPDATE vec SET name=? WHERE id=? AND name<>?", [(i["name"], i["id"], i["name"]) for i in items])
    c.commit()
    have = {r[0]: (r[1], r[2], r[3]) for r in c.execute("SELECT id, sig, model, dim FROM vec")}
    todo = [i for i in items if have.get(i["id"]) != (item_sig(i), MODEL, DIM)]
    gone = set(have) - {i["id"] for i in items}
    if gone:
        c.executemany("DELETE FROM vec WHERE id=?", [(g,) for g in gone])
        c.commit()
    print(f"{len(items)} images, {len(todo)} to embed, {len(gone)} removed")
    if args.limit:
        todo = todo[: args.limit]
    done = 0
    for s in range(0, len(todo), BATCH):
        chunk, parts, ok = todo[s : s + BATCH], [], []
        for it in chunk:
            try:
                parts.append(image_part(thumb_path(it["id"])))
                ok.append(it)
            except Exception as e:  # unreadable file: skip, keep going
                print(f"  skip {it['id']} {it['name']}: {e}", file=sys.stderr)
        if not ok:
            continue
        for it, v in zip(ok, embed_batch(parts)):
            c.execute(
                "INSERT OR REPLACE INTO vec VALUES(?,?,?,?,?,?,?)",
                (it["id"], it["name"], it["ext"], item_sig(it), MODEL, DIM, v.tobytes()),
            )
        c.commit()
        done += len(ok)
        print(f"  {done}/{len(todo)}", flush=True)
    print("done")


def load(c: sqlite3.Connection):
    rows = c.execute("SELECT id, name, v FROM vec WHERE model=? AND dim=?", (MODEL, DIM)).fetchall()
    if not rows:
        sys.exit("index is empty: run `index` first")
    ids = [r[0] for r in rows]
    names = [r[1] for r in rows]
    m = np.frombuffer(b"".join(r[2] for r in rows), dtype=np.float32).reshape(len(rows), DIM)
    return ids, names, m


def show(ids, names, scores, k, skip=None) -> None:
    for j in np.argsort(-scores):
        if ids[j] == skip:
            continue
        print(f"{scores[j]:.3f}  {names[j]}  eagle://item/{ids[j]}")
        k -= 1
        if k == 0:
            break


def cmd_search(args) -> None:
    ids, names, m = load(db())
    q = embed_batch([{"parts": [{"text": f"task: search result | query: {args.query}"}]}])[0]
    show(ids, names, m @ q, args.k)


def cmd_like(args) -> None:
    ids, names, m = load(db())
    if args.ref in ids:
        i = ids.index(args.ref)
    else:
        hits = [j for j, n in enumerate(names) if args.ref.lower() in n.lower()]
        if len(hits) != 1:
            sys.exit(f"{len(hits)} items match {args.ref!r}: " + ", ".join(names[j] for j in hits[:8]))
        i = hits[0]
    print(f"similar to: {names[i]}")
    show(ids, names, m @ m[i], args.k + 1, skip=ids[i])


def cmd_stats(_args) -> None:
    c = db()
    n, = c.execute("SELECT COUNT(*) FROM vec").fetchone()
    models = c.execute("SELECT model, dim, COUNT(*) FROM vec GROUP BY 1,2").fetchall()
    print(f"{DB_PATH}  {DB_PATH.stat().st_size / 1e6:.1f} MB  {n} vectors  {models}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("index"); a.add_argument("--limit", type=int, default=0); a.set_defaults(f=cmd_index)
    a = sub.add_parser("search"); a.add_argument("query"); a.add_argument("-k", type=int, default=20); a.set_defaults(f=cmd_search)
    a = sub.add_parser("like"); a.add_argument("ref"); a.add_argument("-k", type=int, default=20); a.set_defaults(f=cmd_like)
    a = sub.add_parser("stats"); a.set_defaults(f=cmd_stats)
    args = p.parse_args()
    args.f(args)


if __name__ == "__main__":
    main()
