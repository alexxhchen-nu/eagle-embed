# eagle-embed: design

Vocabulary follows the `codebase-design` skill: **module** (anything with an interface and an
implementation), **interface** (everything a caller must know, not just signatures), **seam** (where
an interface lives and behaviour can be swapped), **adapter** (a thing that satisfies an interface at
a seam), **depth** (a lot of behaviour behind a small interface).

Status legend: **built** = exists and was run; **planned** = designed here, not written yet.

## 1. What it is, in plain words

Eagle holds your reference images. Today you find them by folder, tag or name.
eagle-embed lets you find them by **what they look like**: type "retro hand-drawn poster"
(any language) or point at one image and ask for "more like this".

How: every image is turned into a "fingerprint" (1536 numbers) by Google's Gemini Embedding 2.
Images that look alike get similar fingerprints. A search turns your words into a fingerprint too
and lists the images whose fingerprints are closest.

## 2. The pieces, for non-technical readers

| Piece | Plain-language job | Status |
|---|---|---|
| **Eagle app + library** | Where your images live. This tool never changes them | existing |
| **Eagle local API** (`localhost:41595`) | Eagle's front desk: other programs on your PC can ask it for the image list and thumbnails. Works only while Eagle is open | existing |
| **Gemini Embedding 2** (Google) | The fingerprint maker. Takes an image or a sentence, returns the numbers. About $0.00012 per image | existing service |
| **`embeddings.db`** (`~/.local/share/eagle-embed/` by default) | A notebook of fingerprints, one line per image (7.5 MB for 912 images). Can be deleted and rebuilt for about $0.1 | **built** |
| **Indexer** | The clerk. Finds images without a fingerprint, gets one from Gemini, writes it in the notebook. Skips everything already done | **built** |
| **Searcher** | The matcher. Compares your question's fingerprint with every image's and returns the closest | **built** |
| **Index doorbell** | Runs the indexer when something happens, never on a timer: a new image appears, you log on, the PC wakes from sleep, or you run `index` by hand. Two runs at once are safe (the later waits) | **built** for the author's PC as a personal watcher plus two scheduled-task triggers (not part of this repository); `index` itself, with its lock, is |
| **`serve`** | A small always-on receptionist: other programs send it a web request and get search results back. Listens on your PC only | **built**; starts at logon through the scheduled task `eagle-embed-serve` (`ops/eagle-embed-serve-task.ps1`), checked running under that task. Reboot not yet tried |
| **Eagle plugin** | A search window inside Eagle: search box, thumbnails, click to jump to the image | **built and working** in a real window (search, thumbnails, dark theme, click-to-select); a few buttons not yet exercised (see slice 4) |
| **Flow Launcher plugin** | Type `es retro poster` in Flow Launcher and get the results | **built and working** in Flow (user-confirmed; screenshot shows results under `es`); Enter-opens-in-Eagle was reported as "works well" without naming that step; no thumbnails; known gap: results appear while the Chinese IME is still composing pinyin (see slice 3) |
| **Agent access (MCP)** | Lets an AI agent search your library | later |

## 3. Modules

The script was split into the `eagle_search/` package (slice 0, done). `eagle_embed.py` is now only a
launcher, so the watcher hook and the README commands are unchanged. Interfaces stay small, so each piece can change without the others.

### Core modules (inside one Python package)

| Module | Interface (what a caller must know) | Hidden behind it | Adapters at its seam |
|---|---|---|---|
| **Library** | `images() -> [ImageRef(id, name, ext, sig)]`; `thumbnail(id) -> JPEG bytes, longest side ≤ 1024`. Raises `LibraryUnavailable` when the source cannot be read. Deleted and non-image items are never returned | Eagle HTTP calls, percent-encoded paths, resizing, RGBA flattening | `EagleApi` (now); `FakeLibrary` (tests); a plain folder of images (possible later) |
| **Embedder** | `name`, `dim`; `images(blobs: [bytes]) -> [vector]` (one per JPEG, same order); `query(text) -> vector`. Vectors are unit length. Raises `EmbedderError` after its own retries, or when no key is configured (checked on first use, so `like` and `stats` work without a key) | REST shapes, batching, backoff, the query prefix or task field, renormalising, key lookup | `GeminiEmbedder` (built, run live); `JinaEmbedder` (built from Jina's published request schema, tested against a stub only, **not run live**); `FakeEmbedder` (tests). Chosen by `provider` in the settings below |
| **Store** | `known() -> {id: (sig, model, dim)}`; `put(rows)`; `drop(ids)`; `rename([(id, name)])`; `vectors(model, dim) -> (ids, names, matrix)`; `summary() -> [(model, dim, count)]`; `version()` changes whenever contents change, including from another process | SQLite, WAL, BLOB packing, transactions | `SqliteStore` and `MemoryStore` (both built) |
| **Indexer** (deep) | `sync(limit=None) -> Report(embedded, skipped, removed, failed)`. Idempotent. One writer at a time | Diffing by signature, batching 16 at a time, per-batch commit, skipping unreadable images | none: it is a caller of the three modules above |
| **Searcher** (deep) | `text(q, k) -> [Hit(id, name, score)]`; `resolve(ref) -> (id, name)` where `ref` is an id or a fragment of exactly one name; `similar(id, k) -> [Hit]`. Sorted by score, best first, exactly `k` hits (the item itself excluded). Raises `IndexEmpty`, `UnknownItem`, `Ambiguous(names)` | One matrix–vector product, caching the matrix until `Store.version()` changes | none |

The **Indexer and Searcher are the deep modules**: two short interfaces carry almost all of the
behaviour. Library, Embedder and Store are small adapters-in-waiting: each exists because something
really varies across it. Each has two adapters (the real one and a test fake), which makes the seam
real rather than hypothetical. Deletion test: remove Indexer and the diff/batch/skip logic reappears
in every caller; remove Store and SQL leaks into Indexer and Searcher.

### Outer seam: the service interface

`serve` is an adapter that exposes Indexer and Searcher over HTTP, so callers written in other
languages (JavaScript in Eagle, Flow Launcher, an agent) can use them. The command-line tool is a
second adapter that calls the same modules in-process. UIs never touch Store, Embedder or Library.

```mermaid
flowchart TB
  subgraph UI["Adapters at the outer seam (callers)"]
    CLI[CLI]
    PLG[Eagle plugin]
    FL[Flow Launcher plugin]
    MCP[Agent / MCP]
  end
  SRV[serve: HTTP adapter]
  subgraph CORE["Core package"]
    IDX[Indexer]
    SRC[Searcher]
    LIB[Library]
    EMB[Embedder]
    STO[Store]
  end
  EAG[Eagle API :41595]
  GEM[Gemini Embedding 2]
  DB[(embeddings.db)]
  W[Watcher: new image]
  CLI --> IDX
  CLI --> SRC
  PLG --> SRV
  FL --> SRV
  MCP --> SRV
  SRV --> IDX
  SRV --> SRC
  W --> IDX
  IDX --> LIB
  IDX --> EMB
  IDX --> STO
  SRC --> EMB
  SRC --> STO
  LIB --> EAG
  EMB --> GEM
  STO --> DB
  PLG -. "select item" .-> EAG
```

### Repository layout and setups

One repository, separate setups per front end. The core and each adapter share nothing except the HTTP contract of section 4.

```
eagle_embed.py, eagle_search/      core: Library, Embedder, Store, Indexer, Searcher, CLI   (built)
skills/eagle-embed/                agent manual for the search tool                          (built)
ops/                               scheduled-task registration for `serve`, and plugin installers   (built)
adapters/flow-launcher/            plugin.json, plugin.go (Go, one exe), tests, Images/      (built)
adapters/eagle-plugin/             Vite + React app: public/manifest.json, src/, test/; Eagle loads dist/   (built)
docs/
```

| | Flow Launcher plugin | Eagle window plugin |
|---|---|---|
| Runtime | A subprocess Flow starts for each call; stdout is the reply | A persistent Electron window running JavaScript |
| Manifest | `plugin.json` (`ID`, `ActionKeyword`, `Language`, `ExecuteFileName`) | `manifest.json` (`id`, `main.url`, size, `devTools`) |
| Installed in | `%APPDATA%\FlowLauncher\Plugins\<folder>` (the `userdata` command opens it) | Eagle's plugin menu, created via Developer Options |
| Talks to | `serve` over HTTP, standard library only | `serve` over HTTP with `fetch`; Eagle through `eagle.item` |
| Opens a result with | `eagle://item/<id>` | `eagle.item.select([id])` |
| Own install script | `ops/install-flow-plugin.ps1` (built: runs the Go tests, builds the exe, copies it into Flow's Plugins folder) | `ops/install-eagle-plugin.ps1` (built: builds, then links dist/ into Eagle's Plugins folder) |

They are separate setups because every row differs, and a change to one cannot break the other.
They stay in one repository so the contract and the core change together. If the Flow plugin is ever
submitted to Flow's Plugin Store, extract `adapters/flow-launcher/` into its own repository then
(the store expects a plugin repository with a GitHub release zip).

### Settings: your own base URL, API key and model

The embedding model is configuration, not code. Precedence for every value: **environment variable > config file > provider default**.
Config file: `~/.config/eagle-embed/config.toml` (see `config.example.toml`); show the effective values with `eagle_embed.py config`.

| Setting | Env variable | Meaning | Default (gemini / jina) |
|---|---|---|---|
| `[embed] provider` | `EAGLE_EMBED_PROVIDER` | which adapter to use | `gemini` |
| `[embed] model` | `EAGLE_EMBED_MODEL` | the model; only models that embed images and text are accepted | `gemini-embedding-2` / `jina-embeddings-v4` |
| `[embed] dim` | `EAGLE_EMBED_DIM` | vector size, checked against the model's range | `1536` / `1024` |
| `[embed] base_url` | `EAGLE_EMBED_BASE_URL` | where the API lives: the vendor, or your own proxy or gateway | vendor endpoint |
| `[embed] api_key_env` | `EAGLE_EMBED_API_KEY_ENV` | the **name** of the variable that holds the key | `GEMINI_API_KEY` / `JINA_API_KEY` |
| `[store] path` | `EAGLE_EMBED_DB` | the vector database file | `~/.local/share/eagle-embed/embeddings.db` |
| `[eagle] url` | `EAGLE_API` | Eagle's local API | `http://localhost:41595` |
| `[serve] host`, `port` | `EAGLE_EMBED_HOST`, `EAGLE_EMBED_PORT` | loopback only; any other host is rejected | `127.0.0.1`, `8737` |

Rules:
- **A key is never read from the config file** (a `api_key` entry is an error and is not echoed). The key comes from the variable that `api_key_env` names, or from a `NAME=value` line in `~/.config/mise/secrets.env`.
- **One database holds one embedding space.** Changing provider, model or `dim` makes the index look empty (`IndexEmpty` says what the store does hold) until `index` re-embeds every image. Old vectors stay until then.
- Only the core embeds. The plugins never see the embedding key. The Flow Launcher plugin has no model setting (its only setting is the `serve` address); the Eagle plugin can read and write the `[embed]` settings and store a typed key through the token-protected `/config` routes of `serve` (section 4), which write the same config file as editing it by hand.
- `eagle_embed.py check` is a live self-test of the chosen provider (about three embeddings): it verifies dimension, unit length, and that "a solid red image" is closer to a red image than to a blue one.

## 4. The service interface (`serve`, built)

JSON, bound to `127.0.0.1` only (not reachable from the network). Default port `8737` (`[serve] port` or
`EAGLE_EMBED_PORT`); start it with `eagle_embed.py serve`. Three groups of routes:

- **Search routes** (`/health`, `/search`, `/like`): read-only, no token. They disclose image names and scores only.
- **Settings routes** (`/config...`): read and change the embedding configuration. They need a token (below).
- **Index routes** (`/index`, `/index/status`): start one indexing run and report on it, so the plugin's "Index new images" button needs no terminal. They need the same token and Host checks as the settings routes.

### Search routes

| Request | Success | Errors |
|---|---|---|
| `GET /health` | `{"model", "dim", "vectors", "eagle": true/false}` | never fails; `eagle:false` when Eagle cannot be reached |
| `GET /search?q=<text>&k=<n>` | `{"results":[{"id","name","score"}]}` | `400` missing `q`; `503` index empty; `502` Gemini failed |
| `GET /like?id=<id or name part>&k=<n>` | same shape, the item itself excluded | `404` unknown item; `409` name matches several (body lists them); `503` index empty |

Invariants a caller may rely on:
- `k` defaults to 20, is capped at 100.
- Results are sorted by `score` descending; `score` is cosine similarity in [-1, 1].
- A search made after an indexing run finished sees the new vectors without restarting `serve`.
- Errors are JSON `{"error": "<message>"}` with the status above.
- Every reply carries `Access-Control-Allow-Origin: *`, `Access-Control-Allow-Methods: GET, POST, PUT, OPTIONS`, `Access-Control-Allow-Headers: Content-Type, X-Embed-Token`. `OPTIONS` answers `204` and never needs a token. Replies are `Cache-Control: no-store`.

### Settings routes

Two ways set the model, and both write the same file, `~/.config/eagle-embed/config.toml` (section 3, "Settings"): editing it by hand, and the form in the Eagle plugin's Settings, which calls these routes. A value forced by an `EAGLE_EMBED_*` environment variable of the `serve` process wins over the file and cannot be changed through the routes (it is reported in `locked`).

| Request | Success | Errors |
|---|---|---|
| `GET /config` | `200` `{"embed": {provider, model, dim, base_url, api_key_env}` (what is in effect: env > file > default), `"key_present"` (is a key available for `api_key_env`; the key is never returned), `"sources"` (per field `env`/`file`/`default`), `"locked"` (fields forced by environment), `"catalog"` (per provider: `defaults`, and `models` with each model's `[min, max]` dim), `"config_path"`, `"secrets_path"`, `"running": {model, dim}` (what searches use now), `"vectors"` (stored for the running model and dim)`}` | `500` config file or environment unusable |
| `PUT /config` body `{"embed": {all five fields}, "api_key": "<optional>"}` | `200`, the `GET /config` body plus `"reindex_needed"` (true when the new model and dim have no stored vectors) | `400` invalid (same rules as the config file: known provider, model supported by it, dim in its range, key variable NAME, http(s) URL; key with characters `secrets.env` cannot hold); `409` tries to change a locked field (names the variable); `413`; `500` file not writable or not safely editable |
| `POST /config/test` body as above | `200` `{"ok", "lines"}`: the `check` self-test of that candidate (3 embeddings). A typed `api_key` is used for this call only, else the stored key. A provider failure is `200` with `ok:false` and a `FAIL ...` line | `400` invalid |
| `POST /config/reload` (no body) | `200`, like `GET /config` plus `reindex_needed`: re-reads the file and environment (after a hand edit) and applies them | `500` file unusable (the running settings stay) |

Saving (`PUT`) validates, writes the `[embed]` keys (provider, model, dim, base_url, api_key_env) in place, keeping comments, every other section, the line endings and the inline comments of replaced values; creates the file and folders when missing; writes atomically (temp file, then replace); refuses, touching nothing, when the result would not parse to "old file with only [embed] changed". A typed key is written to `secrets.env` (`~/.config/mise/secrets.env`, `EAGLE_EMBED_SECRETS` overrides) as `NAME=value` for the `api_key_env` name: an existing line is replaced, otherwise one is appended, other lines stay. It never goes into `config.toml`, a response or a log. Then the running service swaps in the new embedder and searcher, so no restart is needed; `/health` reports the new model and dim at once. The `[store]`, `[eagle]` and `[serve]` sections are read at start only: changing them needs a restart. Changing the model or dim does not touch stored vectors: until `index` has run, `/search` answers `503` ("no vectors for ...") and `reindex_needed` is true.

A key given in the environment of the `serve` process wins over `secrets.env` (the precedence is the same everywhere), so a key typed in the form for a variable that is also set in the environment is stored but not used.

#### Access token and threat model

Any web page the user opens can send requests to `127.0.0.1`, including the `PUT`s above, and `Access-Control-Allow-Origin: *` is needed so that the Eagle plugin (a `file://` page) can read replies. Without protection a malicious page could rewrite `base_url` to its own server and collect the API key on the next search, or replace the key. Two checks stop that, and both apply to every settings route (including `GET /config`):

1. **`X-Embed-Token` header.** The token is 64 random hex characters in `~/.config/eagle-embed/serve.token` (`EAGLE_EMBED_TOKEN_FILE` overrides), created by `serve` at start when the file is missing or empty (`secrets.token_hex(32)`), read once per start, compared in constant time, never logged or printed (only its path is). Missing or wrong: `401`, nothing is changed and nothing is built. A web page cannot read that file, and a custom header makes the browser send a preflight first (`OPTIONS` is open, the real request then lacks the token). The Eagle plugin window runs with Node and reads the file itself; any other caller reads it the same way.
2. **`Host` header** must be `127.0.0.1`, `localhost` or `[::1]` (optional port), else `403`: this blocks DNS rebinding, where a page on `evil.example` resolves that name to `127.0.0.1` and so becomes same-origin with `serve` while sending `Host: evil.example`.

Also: request bodies over 64 KB are `413`; a key is limited to printable ASCII without quotes, `#`, `$`, backslash or spaces, so it cannot inject lines into `secrets.env`; the test route reports provider errors with the typed key masked. Not defended: another program running as the same user can read the token file and `config.toml` anyway; the token protects against web pages, not against local malware. The search routes need no token on purpose; they expose only names and scores of the user's images, and they were already reachable this way.

### Index routes

An indexing run is started only by a user action (the plugin button, or `index` on the command line, or the watcher and wake-up hooks); `serve` never starts one by itself and has no timer. The run is one background thread inside `serve`, so the HTTP reply returns at once and the caller polls `GET /index/status` while it goes.

| Request | Success | Errors |
|---|---|---|
| `POST /index` (no body, or `{}`) | `202` the status object (below) with `"state":"running"` | `409` `{"error", "state":"running"}`: a run already goes in this service, nothing is started; `409` `{"error", "state":"busy"}`: another process (the command line, the watcher) holds the index lock, nothing is started; `400` the body is not a JSON object; `401`, `403` as for the settings routes |
| `GET /index/status` | `200` the status object | `401`, `403` |

Status object: `{"state": "idle"|"running"|"done"|"failed"|"busy", "total", "todo", "embedded", "failed", "removed", "reason": null|"eagle"|"embedder"|"other", "error": null|string, "finished_at": null|epoch seconds}`.

- `idle`: no run since the service started (all counters 0). `running`, then `done` or `failed`; `busy` is what the last start attempt found when another process held the lock.
- `total` is the number of images Eagle listed, `todo` how many needed embedding when the run began, `embedded` how many are stored so far (it grows after every batch of 16, and a search already sees them), `failed` thumbnails that could not be read (they are retried by the next run), `removed` vectors dropped for images that left the library (known when the run ends). `total` is 0 until Eagle has answered.
- `failed` carries `reason`: `"eagle"` when Eagle's local API did not answer (is Eagle running?), `"embedder"` for a provider or key problem, `"other"` for anything else; `error` is the message, never a key. Vectors stored before the failure stay stored, and the next `POST /index` carries on from there.
- `done` and `failed` stay readable until the next run starts; `finished_at` is when the run ended.
- The run opens its own store connection and uses the embedder the service has when the request arrives. It takes the same lock file as the command line (`<database>.lock`) but does not wait for it: `index` on the command line waits for a running `index`, `serve` answers `409` `busy`. Two runs against one database therefore never overlap, whoever started them.

### Caller constraints: Flow Launcher plugin (from Flow's docs, read 2026-12-07)

Source: `develop-python-plugins.md`, `plugin.json.md`, `json-rpc.md`, `AllowedLanguage.md` in Flow-Launcher/docs.

| Rule from Flow | What it means here |
|---|---|
| `plugin.json` is required, with `ID` (32-char UUID), `ActionKeyword`, `Name`, `Description`, `Author`, `Version`, `Language`, `Website`, `IcoPath`, `ExecuteFileName` | One manifest per plugin; `ActionKeyword` is `es` |
| A Python plugin subclasses `FlowLauncher` from the `flowlauncher` module and implements `query(self, query)` returning a list of result dicts (`Title`, `SubTitle`, `IcoPath`, `ContextData`, `JsonRPCAction`, `Score`) | The plugin holds no search logic: `query` calls `serve` and maps `Hit` to a result dict |
| `JsonRPCAction` names a method that **must be a method of the plugin class**, with its parameters | `open_item(id)` opens `eagle://item/<id>`; `context_menu(data)` can offer "copy name" later |
| Flow's embedded Python is isolated and does not put the script folder on `sys.path`; the documented fix is a `sys.path` block at the top of `main.py` | The plugin copies that block verbatim |
| Dependencies must be bundled in a `lib/` folder (Flow aims for no manual `pip install`); compiled libraries risk version mismatch | The plugin uses only the standard library (`urllib`) plus `flowlauncher`; it must not import numpy, Pillow or `eagle_search` |
| `Score` 0-100 orders results; with an action keyword it may stay 0. Flow boosts results the user picked before, matched by `Title` and `SubTitle` | Keep `Title` (item name) and `SubTitle` stable between queries |
| `IcoPath` is a path relative to the plugin folder (docs example) | Result thumbnails need a local image path; `serve` would have to return one. Open question |
| Publishing to Flow's store needs a GitHub release zip built by a workflow, and a review | Not needed for personal use: the plugin folder is installed locally |
| Flow calls `query` every time the user types; for executable plugins it starts the process per call, passes the JSON request as the first argument, reads the reply from stdout and the process exits. Output on stderr can be treated as an error | The plugin must start fast and print only JSON to stdout. This is why it calls the always-on `serve` and never `uv run eagle_embed.py` (which would start Python and load numpy on each keystroke) |
| Local testing: run `userdata` in Flow, copy the plugin folder into `Plugins`, run Restart Flow Launcher. Python and JS plugins can then be edited in place. Two folders with one `ID`: only the highest `Version` loads; equal versions load neither | Keep one folder per plugin `ID` |

Checked on this machine (2026-12-07): Flow Launcher 2.1.4 is installed and is the latest release; its `PythonExecutablePath` is empty, so Flow would download its own embedded Python for a Python plugin. Machine rules say mise owns every runtime, so the plugin is an **Executable plugin written in Go** (mise provides Go 1.27): one `.exe`, no runtime for Flow to download, fast start. Built output is not committed (`*.exe` is ignored); `ops/install-flow-plugin.ps1` rebuilds it.

Behaviour built in because Flow starts a process per call: results are capped at 12; queries under 2 characters do not call the service; a cross-process **debounce** (each keystroke writes a ticket file, waits 300 ms, and only the newest ticket searches) so typing does not send one embedding request per letter; `es like <name part>` finds similar items; Shift+Enter offers "Copy name" and "Copy Eagle link"; when `serve` is down the first row offers to start the scheduled task; the service address comes from `EAGLE_EMBED_URL` and only loopback is accepted.

Not yet verified: that `Flow.Launcher.OpenUrl` opens an `eagle://` link (the documented built-in action is "open a URL in the default browser"; `eagle://` is registered to Eagle in Windows); that `ShellRun` starts the task; how Flow treats the stdout of a process it has already moved on from; icons per result (the docs give `IcoPath` as a path relative to the plugin folder, so item thumbnails would need `serve` to return one). `PythonV2` and `ExecutableV2` are listed in Flow's API but undocumented; this plugin uses `executable`.

## 5. Flows

### A. Indexing (built, as one script)

```mermaid
sequenceDiagram
  participant Eagle
  participant Watcher
  participant Indexer
  participant Library
  participant Embedder
  participant Store
  Eagle->>Watcher: new item folder appears
  Watcher->>Watcher: wait for metadata, tag + rename (existing)
  Watcher->>Indexer: sync()
  Indexer->>Library: images()
  Indexer->>Store: known()
  loop new or changed images, 16 per batch
    Indexer->>Library: thumbnail(id)
    Indexer->>Embedder: images(blobs)
    Indexer->>Store: put(rows)
  end
  Indexer->>Store: drop(removed ids), rename(changed names)
```

### B. Search by words

`Searcher.text(q, k)`: embed `q` with the query prefix, one matrix–vector product against all stored
vectors, return the top `k` as `Hit(id, name, score)`. Callers render `eagle://item/<id>` themselves.

### C. More like this

`Searcher.similar(ref, k)`: use the stored vector of the chosen image as the query. No Gemini call.

### D. Search from the Eagle plugin (planned)

Plugin sends `GET /search?q=...` to `serve` -> gets `[{id, score}]` -> `eagle.item.getByIds(ids)` ->
shows each item's `thumbnailURL` -> click calls `eagle.item.select([id])`.
(Eagle's plugin API has no "item added" event, so the watcher stays; the plugin is a search UI only.)

## 6. Inputs and outputs

| Caller | Input | Output |
|---|---|---|
| CLI `index` | none (reads Eagle and the key) | progress lines; rows in `embeddings.db` |
| CLI `search "text" -k N` | a sentence, N | N lines: score, name, `eagle://item/<id>` |
| CLI `like <id or name part> -k N` | an item | N similar items |
| CLI `stats` | none | db path, size, vector count, model, dimension |
| Eagle / Flow Launcher plugin, agent | text or an item id, via section 4 | `[{id, name, score}]`; the UI shows thumbnails |

## 7. Data

`embeddings.db` (SQLite), table `vec`:

| column | meaning |
|---|---|
| `id` | Eagle item id (primary key) |
| `name` | item name at last index run (display only, refreshed every run) |
| `ext` | file extension |
| `sig` | `size:widthxheight`; decides whether the image changed |
| `model`, `dim` | `gemini-embedding-2`, 1536; a different model or dimension means re-embed |
| `v` | 1536 float32 values, unit length (6144 bytes) |

## 8. Decisions

- Exact search, no vector index library: a few thousand vectors compare in milliseconds.
- One model per database. Switching models means rebuilding it.
- Image identity is size and dimensions, not Eagle's modification time (tag and rename edits bump that).
- Thumbnails, not originals, go to Google; the longest side is capped at 1024 px.
- Paid-tier Gemini key only: the free tier lets Google use submitted data to improve its products.
- The database is derived data: losing it costs a rebuild, not information.
- UIs are callers of one interface; none of them contains search logic.
- `serve` binds to loopback only.

## 9. Failure behaviour

| Situation | Result |
|---|---|
| Eagle closed | `sync` cannot run (needs Eagle's item list and thumbnails) and the Eagle plugin is unavailable. `text` and `similar` still work from `embeddings.db` (plus Gemini for query text), but `eagle://` links open nothing |
| Missing or placeholder key | exits with a message naming `~/.config/mise/secrets.env` |
| Gemini 429 or 5xx | Embedder retries with backoff up to 6 times, then raises `EmbedderError`; vectors already stored are kept (commit per batch) |
| An image cannot be read | skipped, counted in `Report.failed`; the rest continue |
| Non-ASCII file names | Eagle returns thumbnail paths percent-encoded; Library decodes them (fixed) |
| Two `sync` runs at once (watcher plus manual) | planned: a lock so one writer runs at a time; the second exits quietly |

## 10. Delivery plan

Each slice depends only on the interface of the one before it, and can ship alone.

| # | Slice | Done when |
|---|---|---|
| 0 | Split the script into the modules of section 3, no behaviour change | **Done.** `index` reports 0 to embed; `stats` shows 912 vectors; the 3 search queries return identical output to before. One intended difference: `like` used to print k+1 hits (an off-by-one) and now prints exactly k |
| 1 | Tests through the interfaces using `FakeLibrary`, `FakeEmbedder`, `MemoryStore` | **Done.** Skip-unchanged, rename-without-re-embed, remove-deleted, ranking order, `IndexEmpty`, `Ambiguous`, both stores against one contract, plus settings, the two embedding adapters (against a stub server), `check`, and `serve` (handler and real socket) |
| 2 | `serve` per section 4 | **Done.** Every row of the table was exercised with `curl` against the live server and by tests; a search after another connection indexed sees the new vectors without a restart |
| 3 | Flow Launcher plugin (Executable, Go, calls `serve`) | **Done.** 10 Go tests; Flow loads it; the exe returns correct results when run with Flow's JSON request; in Flow itself `es` returns result rows with similarity (user's screenshot) and the user reports it works well. **Known gap:** while a Chinese IME is composing (`es fu'gu'h'bao`), Flow sends the pinyin letters as the query, so the rows shown are noise and each change can cost an embedding call; a filter for composition-style input (letters joined by apostrophes) is proposed, not built. **Not independently confirmed:** that Enter opens the item in Eagle, "Copy name"/"Copy Eagle link", and the start-the-service row |
| 4 | Eagle window plugin | **Done.** Verified from the user's screenshots of the real window: opens, health dot green, the query 复古手绘海报 returns cards with thumbnails and "63% similar" etc., dark theme applied, requests from the plugin window to `serve` work (CORS fine), and **clicking a card selects that item in Eagle** (the clicked card is highlighted and Eagle's detail panel shows the same item, 飞跃蓝天的攀岩女孩 波尔图摇滚赛事海报). The hover "Similar" button is visible. Also 13 Node tests of its logic. **Not yet exercised:** pressing "Similar", "Select all in Eagle", "Back", and the red-dot messages when `serve` is stopped |
| 5 | Agent access (MCP) | an agent can call search and similar |

## 11. Open questions

- Autostart of `serve`: done (scheduled task). After a reboot it should come up by itself; not yet observed.
- CORS for the Eagle plugin window: works (search results appeared in the real plugin window).
- `JinaEmbedder` has never run against the real API (no Jina key on this machine): run `eagle_embed.py check` after adding `JINA_API_KEY`. Its image encoding (raw base64) and its response shape (`data[].embedding`) are inferred from Jina's schema.
- The watcher hook has not yet run on a real newly added image.
- Non-image items (fonts, asset packs) are not indexed; the library has 1394 items, 912 of them images.
