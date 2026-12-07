---
name: eagle-embed
description: Find images in the user's Eagle library by what they look like, using Gemini Embedding 2. Use when the user wants to search Eagle by a description in any language ("retro hand-drawn poster", "复古手绘海报"), find images similar to a given one, refresh the semantic index after adding images, or check how many images are indexed. Not for tagging or renaming (use eagle-organize) or for editing a single item (use eagle).
---

# eagle-embed

Semantic image search over the Eagle library. Every image has a stored 1536-number fingerprint;
a query is fingerprinted the same way and the closest images are returned. Design and module
boundaries: `docs/DESIGN.md` in the repository.

## Where it lives

The tool is a repository, not part of this skill folder:

```
EAGLE_EMBED_HOME = ~/dev/projects/eagle-embed        (clone https://github.com/alexxhchen-nu/eagle-embed if missing)
```

Run every command from `$EAGLE_EMBED_HOME`.

## Commands

```
uv run --script eagle_embed.py search "retro hand-drawn poster" -k 20   # words -> closest images
uv run --script eagle_embed.py like <item id | name part> -k 20         # images similar to one image
uv run --script eagle_embed.py index                                    # embed new or changed images only
uv run --script eagle_embed.py stats                                    # db path, size, vector count
uv run --script eagle_embed.py config                                   # effective settings; never prints keys
uv run --script eagle_embed.py check                                    # live self-test of provider, model, key (~3 embeddings)
uv run --script eagle_embed.py serve                                    # JSON over http://127.0.0.1:8737: /health /search?q=&k= /like?id=&k=
```

Each result line is `score  name  eagle://item/<id>`. The link opens the item in Eagle. Scores are
cosine similarity; in this library the top hits sit around 0.6 for text queries and 0.8 for `like`.

- `like` needs a name fragment that matches exactly one item, or an id. Several matches: it lists them and stops.
- `search` and `like` read only `embeddings.db` (and Gemini for the query text). `index` needs Eagle running.
- `index` is idempotent and cheap to repeat: an unchanged image is never sent again.

## Requirements

- The embedding provider, model, dimension and API base URL are settings (`~/.config/eagle-embed/config.toml`, env variables override it; see `config.example.toml`). The key comes from the variable named by `api_key_env` (default `GEMINI_API_KEY`) in the environment or in `~/.config/mise/secrets.env`; it is never accepted in the config file. Use a **paid-tier** Gemini key: the free tier lets Google use submitted data to improve its products. Never print a key.
- Eagle running on `localhost:41595` for `index`.
- The database is `D:\Eagle\embeddings.db` (override with `EAGLE_EMBED_DB`). It is derived data: deleting it only costs a rebuild (about $0.1 for ~900 images).

## Automatic indexing

The `eagle-organize` watcher runs `index` after it tags and renames a new image, through the
`EAGLE_ORGANIZE_AFTER_PASS` environment variable (see `ops/eagle-organize-task.ps1`). Do not start a second watcher.

## Do not

- Do not change the provider, model or dimension without re-running `index`: one database holds one embedding space, and searches report an empty index until it is rebuilt.
- Do not send originals anywhere; the tool sends thumbnails (longest side 1024 px) to Google.
- Do not run two `index` commands at the same time against the same database.
