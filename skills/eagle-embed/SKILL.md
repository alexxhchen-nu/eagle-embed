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
EAGLE_EMBED_HOME = <your clone of https://github.com/alexxhchen-nu/eagle-embed>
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
- The database is `~/.local/share/eagle-embed/embeddings.db` (override with `[store] path` or `EAGLE_EMBED_DB`). It is derived data: deleting it only costs a rebuild (about $0.1 for ~900 images).

## Automatic indexing

Run `index` when something happens, not on a timer: when a new image appears in the library (a directory watcher), at logon, after the PC wakes from sleep, or by hand. It skips every image it already embedded, so a run with nothing new costs no API calls, and two runs at once are safe: the later one waits for the earlier one (a lock file next to the database).

The Eagle plugin window has an **Index new images** button for the same thing without a terminal: it asks the running `serve` to start one `index` run (`POST /index`, token in `serve.token`) and shows how many images are done (`GET /index/status`). `serve` must be running, and so must Eagle. If the command line or the watcher is already indexing, the button reports that and starts nothing; if Eagle or the embedding provider fails, it says which one. Pressing it with nothing new is free.

## Do not

- Do not change the provider, model or dimension without re-running `index`: one database holds one embedding space, and searches report an empty index until it is rebuilt.
- Do not send originals anywhere; the tool sends thumbnails (longest side 1024 px) to Google.
- Do not run two `index` commands at the same time against the same database.
