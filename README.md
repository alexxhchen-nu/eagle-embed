# eagle-embed

Semantic search for an [Eagle](https://eagle.cool) library using Gemini Embedding 2.
Search by text (any language) or by example image; results open in Eagle via `eagle://item/<id>`.

## Use

```
uv run --script eagle_embed.py index                    # embed new/changed images (skips the rest)
uv run --script eagle_embed.py search "retro hand-drawn poster" -k 20
uv run --script eagle_embed.py like <item id | name part> -k 20
uv run --script eagle_embed.py stats
```

## How it works

- Reads items and thumbnails from Eagle's local API (`http://localhost:41595`); Eagle must be running.
- Each image (longest side 1024 px, JPEG) goes to `gemini-embedding-2` at 1536 dimensions.
- Vectors are stored L2-normalised as float32 BLOBs in one SQLite file
  (`D:\Eagle\embeddings.db`, override with `EAGLE_EMBED_DB`).
- Search is an exact dot product over all vectors; no ANN index needed at this scale.
- An image is re-embedded only when its size/dimensions, the model or the dimension change.
- Text queries use the documented prefix `task: search result | query: ...`; images get no prefix.

## Setup

`GEMINI_API_KEY` is read from the environment or from `~/.config/mise/secrets.env`.
Never commit keys or the `.db` file.

## Automatic indexing

Run from the Eagle library watcher (`eagle-organize/scripts/watch.py`), which fires on new items
(Windows directory-change notifications, no polling).
