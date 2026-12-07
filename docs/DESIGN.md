# eagle-embed: design

Status legend: **built** = exists and was run; **planned** = designed here, not written yet.

## 1. What it is, in plain words

Eagle holds your reference images. Today you find them by folder, tag or name.
eagle-embed lets you find them by **what they look like**: type "retro hand-drawn poster"
(in any language) or point at one image and ask for "more like this".

How: every image is turned into a "fingerprint" (a list of 1536 numbers) by Google's Gemini
Embedding 2. Images that look alike get similar fingerprints. A search turns your words into a
fingerprint too and lists the images whose fingerprints are closest.

## 2. The pieces and what each one does

| Piece | Plain-language job | Status |
|---|---|---|
| **Eagle app + library** | Where your images live. Nothing here is ever changed by this tool | existing |
| **Eagle local API** (`localhost:41595`) | Eagle's front desk: other programs on your PC can ask it for the image list and thumbnails. Only works while Eagle is open | existing |
| **Gemini Embedding 2** (Google) | The fingerprint maker. Takes an image or a sentence, returns the numbers. Paid per image (about $0.00012) | existing service |
| **`embeddings.db`** (`D:\Eagle\`) | A notebook of fingerprints, one line per image. About 7.5 MB for 912 images. Can be deleted and rebuilt (about $0.1) | **built** |
| **`index`** | The clerk. Looks at which images have no fingerprint yet, gets them from Gemini, writes them in the notebook. Skips everything already done | **built** |
| **`search` / `like`** | The matcher. Compares your question's fingerprint with every image's fingerprint and prints the closest ones | **built** |
| **Watcher** (`eagle-organize-watch`) | The doorbell. When a new image lands in Eagle it tags/renames it, then asks `index` to fingerprint it | **built** (hook added; not yet exercised by a real new image) |
| **`serve`** | A small always-on receptionist, see section 3 | **planned** |
| **Eagle plugin** | A search window inside Eagle: search box, thumbnails, click to jump to the image | **planned** |
| **Flow Launcher plugin / agent (MCP) access** | Other ways to ask the same receptionist | later |

## 3. What is `serve`?

`search` today is a command you type: it starts Python, opens the notebook, asks Gemini about your
sentence, prints a list, and exits. That is fine for a terminal, but a window inside Eagle
(JavaScript) cannot easily run Python commands, and every start costs a reload.

`serve` is the same search logic left **running in the background** on your PC. Anything that wants
a search sends it a small web request and gets a list back:

```
GET http://127.0.0.1:<port>/search?q=retro+poster&k=20
-> {"results":[{"id":"MX6U...","name":"blue-poster-three-figures","score":0.63}, ...]}
```

It only listens on your own computer (`127.0.0.1`). It is not reachable from the internet or your
network, and it holds no new data: it reads the same `embeddings.db`.

One receptionist, many front doors: the Eagle plugin, Flow Launcher and agents all ask the same
`serve`. The matching logic exists once.

## 4. Architecture

```mermaid
flowchart LR
  subgraph PC["Your PC"]
    E[Eagle app + library]
    API[Eagle local API :41595]
    W[Watcher: sees new image]
    IDX[index]
    DB[(embeddings.db)]
    SRV[serve :port]
    CLI[search / like CLI]
    PLG[Eagle plugin window]
    FL[Flow Launcher / agents]
  end
  G[Gemini Embedding 2]
  E --- API
  W -->|new image| IDX
  IDX -->|list + thumbnails| API
  IDX -->|image| G
  G -->|fingerprint| IDX
  IDX --> DB
  CLI --> DB
  CLI -->|query text| G
  SRV --> DB
  SRV -->|query text| G
  PLG -->|search?q=| SRV
  FL -->|search?q=| SRV
  PLG -->|select item id| E
```

## 5. Flows

### A. Indexing (built)

```mermaid
sequenceDiagram
  participant User
  participant Eagle
  participant Watcher
  participant Index
  participant Gemini
  participant DB as embeddings.db
  User->>Eagle: add images
  Eagle->>Watcher: new item folder appears
  Watcher->>Watcher: wait for metadata, tag + rename (existing)
  Watcher->>Index: run index
  Index->>Eagle: item list (id, name, size, width, height)
  Index->>DB: which ids/signatures are already stored?
  loop each new or changed image, batches of 16
    Index->>Eagle: thumbnail path
    Index->>Gemini: image (max 1024 px JPEG)
    Gemini-->>Index: 1536 numbers
    Index->>DB: store id, name, signature, vector
  end
  Index->>DB: drop ids that no longer exist, refresh names
```

### B. Search by words (built as CLI, planned via serve)

1. You type a sentence.
2. The tool prefixes it (`task: search result | query: ...`) and sends it to Gemini.
3. It compares the returned fingerprint to all stored fingerprints (one matrix multiply).
4. It returns the top K: name, score, item id, `eagle://item/<id>`.

### C. More like this (built as CLI)

Same as B, but the query fingerprint is the stored one of the chosen image. No Gemini call.

### D. Search from the Eagle plugin (planned)

1. You type in the plugin window.
2. Plugin sends `GET /search?q=...` to `serve`.
3. `serve` runs flow B and returns `[{id, score}]`.
4. Plugin fetches the items from Eagle (`eagle.item.getByIds`) and shows their thumbnails.
5. You click one: `eagle.item.select([id])` selects it in Eagle.

## 6. Inputs and outputs

| Component | Input | Output |
|---|---|---|
| `index` | Eagle item list and thumbnails; `GEMINI_API_KEY` | rows in `embeddings.db`; progress lines |
| `search "text" -k N` | a sentence, N | N lines: score, name, `eagle://item/<id>` |
| `like <id or name> -k N` | an item id or part of its name | N similar items |
| `stats` | none | db path, size, vector count, model and dimension |
| `serve` (planned) | HTTP `GET /search?q=&k=`, `GET /like?id=&k=`, `GET /health` | JSON as above; `/health` returns model, dimension, vector count |
| Plugin (planned) | typed text, clicks | thumbnail grid; the selected item in Eagle |

## 7. Data

`embeddings.db` (SQLite), table `vec`:

| column | meaning |
|---|---|
| `id` | Eagle item id (primary key) |
| `name` | item name at last index run (display only, refreshed every run) |
| `ext` | file extension |
| `sig` | `size:widthxheight`; decides whether the image changed |
| `model`, `dim` | `gemini-embedding-2`, 1536; a different model or dimension means re-embed |
| `v` | 1536 float32 values, length-normalised (6144 bytes) |

## 8. Decisions

- Exact search, no vector index library: a few thousand vectors compare in milliseconds.
- One model per database. Switching models means rebuilding it.
- Image identity is size and dimensions, not Eagle's modification time (tag and rename edits bump that).
- Thumbnails, not originals, are sent to Google; the longest side is capped at 1024 px.
- Paid-tier Gemini key only: the free tier lets Google use submitted data to improve its products.
- The database is derived data: losing it costs a rebuild, not information.
- `serve` binds to loopback only.

## 9. Failure behaviour

| Situation | Result |
|---|---|
| Eagle closed | `index` cannot run (it needs Eagle's item list and thumbnails) and the plugin is unavailable (it lives inside Eagle). `search` and `like` still work, because they read only `embeddings.db` (plus Gemini for the query text), but `eagle://` links will not open anything |
| Missing or placeholder key | exits with a message naming `~/.config/mise/secrets.env` |
| Gemini 429 or 5xx | retries with backoff up to 6 times, then exits; already stored vectors are kept (commit per batch) |
| An image cannot be read | skipped with a warning; the rest continue |
| Non-ASCII file names | Eagle's thumbnail API returns them percent-encoded; decoded before reading (fixed) |

## 10. Open questions

- Port number and how `serve` autostarts (logon scheduled task, like the existing watcher).
- Does the plugin window need CORS headers on `serve`? To be tested; the plan is to send them.
- The watcher hook has not yet run on a real newly added image.
- Non-image items (fonts, asset packs) are not indexed; the library has 1394 items, 912 of them images.
