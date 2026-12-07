# eagle-embed

Semantic search for an [Eagle](https://eagle.cool) library using an embedding model you choose (Gemini Embedding 2 by default; Jina is built but not yet run live).
Search by text (any language) or by example image; results open in Eagle via `eagle://item/<id>`.

## Use

```
uv run --script eagle_embed.py index                    # embed new/changed images (skips the rest)
uv run --script eagle_embed.py search "retro hand-drawn poster" -k 20
uv run --script eagle_embed.py like <item id | name part> -k 20
uv run --script eagle_embed.py stats
uv run --script eagle_embed.py config                   # show the effective settings (never prints keys)
uv run --script eagle_embed.py check                    # live self-test of the provider, model and key (~3 embeddings)
uv run --script eagle_embed.py serve                    # local HTTP interface on 127.0.0.1:8737 for plugins and agents (search, and model settings behind a token)
```

## How it works

- Reads items and thumbnails from Eagle's local API (`http://localhost:41595`); Eagle must be running.
- Each image (longest side 1024 px, JPEG) goes to the configured embedding model (default `gemini-embedding-2`, 1536 dimensions).
- Vectors are stored L2-normalised as float32 BLOBs in one SQLite file
  (`D:\Eagle\embeddings.db`, override with `EAGLE_EMBED_DB`).
- Search is an exact dot product over all vectors; no ANN index needed at this scale.
- An image is re-embedded only when its size/dimensions, the model or the dimension change.
- Text queries use the documented prefix `task: search result | query: ...`; images get no prefix.

## Setup

Settings: `~/.config/eagle-embed/config.toml`, see `config.example.toml`. You can set the provider, model, dimension,
API base URL and the name of the variable that holds the key; environment variables override the file. The key itself is
read from that environment variable or from `~/.config/mise/secrets.env` (default `GEMINI_API_KEY`) and is never accepted in
the config file. Never commit keys or the `.db` file. One database holds one embedding space: after changing the model or
dimension, run `index` again.

Tests: `uv run pytest -q` (core, no network, no Eagle) and `pnpm test` in `adapters/eagle-plugin` (builds the plugin, then checks its logic and that the build loads from `file://`).

Eagle plugin (React + Vite; UI from Glisse glass, beUI, Dots Engine and Kubai icons): `pwsh -NoProfile -File ops\install-eagle-plugin.ps1` builds it and links `adapters/eagle-plugin/dist` into Eagle; restart Eagle, open the plugin panel and choose "Semantic Search". If scrolling feels slow, turn off "Glass bending" in the plugin's settings.

Flow Launcher plugin (keyword `es`, e.g. `es 复古海报`, `es like taigu`): `pwsh -NoProfile -File ops\install-flow-plugin.ps1` (needs Go; runs its tests, builds the exe), then restart Flow Launcher.

Start `serve` at logon (both plugins need it): `pwsh -NoProfile -File ops\eagle-embed-serve-task.ps1`.

**Switching the embedding model.** Two ways, both write `~/.config/eagle-embed/config.toml`:
(1) edit that file (provider, model, dim, base_url, api_key_env), then press "Reload from file" in the Eagle plugin's Settings, or restart `serve`;
(2) use the Eagle plugin's Settings > Model form (provider, model, dimension, base URL, key variable, and the key itself, which goes to `~/.config/mise/secrets.env`, never to the config file), with a Test button that embeds three samples before you save. Saving applies at once, no restart.
Either way, then run `uv run --script eagle_embed.py index` (re-embeds every image; until it finishes, search says "Not indexed" for the new model). `uv run --script eagle_embed.py check` is the same self-test as the Test button. Values forced by an `EAGLE_EMBED_*` environment variable cannot be changed from the form. The status dot tooltip shows the model in use.

`serve` endpoints: `GET /health`, `GET /search?q=&k=`, `GET /like?id=&k=` (JSON, read-only, no token), and the settings routes `GET/PUT /config`, `POST /config/test`, `POST /config/reload`, which need the `X-Embed-Token` header (the token is created in `~/.config/eagle-embed/serve.token` when `serve` first starts). Loopback only; see `docs/DESIGN.md` section 4.

## Automatic indexing

Run from the Eagle library watcher (`eagle-organize/scripts/watch.py`), which fires on new items
(Windows directory-change notifications, no polling).

## Layout

| Path | What |
|---|---|
| `eagle_embed.py`, `eagle_search/` | the search tool (launcher and package) |
| `skills/` | agent skills: `eagle-embed` (search) and `eagle-organize` (tagging and renaming, copied from `~/.agents/skills`) |
| `ops/` | scheduled-task registration |
| `assets/ai-action/` | Eagle AI Action template |
| `docs/DESIGN.md` | architecture, interfaces, delivery plan |
| `docs/MIGRATION.md` | what moved here from `~/.agents/skills` and `~/bin`, and the cutover steps |
| `AGENTS.md` | rules for agents and contributors: checks to run, Eagle plugin constraints, safety |
| `docs/solutions/` | lessons from solved problems; read the one for the area you are changing before editing it (for the Eagle plugin UI: `ui-bugs/eagle-plugin-glisse-overrides-and-chromium-108.md`) |

Install the agent skills from a clone: `npx skills add . -g -y` (listing them with `--list` was checked; installing from the private GitHub URL was not).
