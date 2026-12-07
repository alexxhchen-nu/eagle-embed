<p align="center">
  <img src="assets/readme/hero.png" alt="eagle-embed: describe the image you mean and find it in your Eagle library. A fan of poster cards with a dot-matrix magnifier." width="100%">
</p>

<p align="center">
  <a href="https://github.com/alexxhchen-nu/eagle-embed/releases/latest"><b>Download</b></a> &nbsp;·&nbsp;
  <a href="#install">Install</a> &nbsp;·&nbsp;
  <a href="#your-data">Your data</a> &nbsp;·&nbsp;
  <a href="docs/DESIGN.md">Design</a> &nbsp;·&nbsp;
  <a href="LICENSE">MIT</a>
</p>

**Type what you remember, not what you named it.** eagle-embed searches your [Eagle](https://eagle.cool) library by what the images look like: "retro hand-drawn poster", "复古手绘海报", "レトロなポスター", or an image you already have and want more of. Click a result and Eagle selects it.

It only reads. Nothing in your library is changed, renamed or moved.

<p align="center">
  <img src="assets/readme/showcase.png" alt="The search window inside Eagle, dark and light theme: a search box, a similarity-scored grid of results, and buttons to clear the selection or select all in Eagle." width="100%">
</p>
<p align="center"><sub>The real plugin window in Eagle's own Chromium. Images are generated demo art, not a library.</sub></p>

## Three ways in

| Where | What you get |
|---|---|
| **Inside Eagle** | A search window in the plugin panel. Follows Eagle's light and dark theme, and speaks English, 简体中文, 繁體中文 and 日本語. "Similar" finds more like the selected image. |
| **Anywhere on Windows** | In Flow Launcher, type `es retro poster`. Enter opens the image in Eagle. |
| **From a terminal or an agent** | `index`, `search`, `like`, `stats`, `check`, `serve`: the same engine behind both plugins. `skills/eagle-embed` is a manual for a coding agent. |

You pick the model, **Gemini Embedding 2** (default) or **Jina**, with your own API key and, if you like, your own gateway URL. Switch it in the plugin's Settings or in a config file.

## Install

You need Windows, Eagle 4 (running), [uv](https://docs.astral.sh/uv/), and an API key from [Google AI Studio](https://aistudio.google.com/apikey) or [Jina](https://jina.ai/embeddings/).

**1. Get the code and your key**

```powershell
git clone https://github.com/alexxhchen-nu/eagle-embed
cd eagle-embed
mkdir $HOME\.config\eagle-embed -Force; copy config.example.toml $HOME\.config\eagle-embed\config.toml   # optional: every value has a default
```

Put the key in an environment variable, or as a line in `~/.config/mise/secrets.env`. It is never written to the config file.

```
GEMINI_API_KEY=your-key
```

```powershell
uv run --script eagle_embed.py check     # three tiny test embeddings; proves the key works
```

**2. Index your library, once**

```powershell
uv run --script eagle_embed.py index
```

About a cent for a hundred images. Run it again after you add images: it skips everything already done.

**3. Start the search service** (the plugins talk to it; it listens on your PC only)

```powershell
pwsh -NoProfile -File ops\eagle-embed-serve-task.ps1    # starts it at every logon
```

**4. Add a front end**, from [Releases](https://github.com/alexxhchen-nu/eagle-embed/releases/latest) (no build tools needed):

- **Eagle plugin**: drag `eagle-embed-search-*.eagleplugin` onto Eagle, then open the plugin panel and choose *Embed Search*.
- **Flow Launcher plugin**: unzip `eagle-embed-flow-plugin-*.zip` into `%APPDATA%\FlowLauncher\Plugins\EagleEmbedSearch` and restart Flow Launcher. Type `es` and a description.

Building from source instead: `ops\install-eagle-plugin.ps1` (needs Node and pnpm) and `ops\install-flow-plugin.ps1` (needs Go).

Or skip the plugins and search from the terminal:

```powershell
uv run --script eagle_embed.py search "retro hand-drawn poster" -k 20
uv run --script eagle_embed.py like <item id or part of a name>
```

## How it works

<p align="center">
  <img src="assets/readme/how-it-works.svg" alt="Once: your Eagle library sends thumbnails to Gemini or Jina, which return a vector per image that is stored in embeddings.db on your PC. Every search: your words are embedded by the local serve process, the nearest vectors are found, and the plugin opens the match in Eagle." width="100%">
</p>

Search is an exact dot product over every stored vector. At library scale that is instant, so there is no approximate index to tune. The `serve` interface, settings and decisions are in [docs/DESIGN.md](docs/DESIGN.md).

## Choose a model

| | Gemini Embedding 2 | Jina |
|---|---|---|
| Default model | `gemini-embedding-2`, 1536 dimensions | `jina-embeddings-v4`, 1024 dimensions |
| Key variable | `GEMINI_API_KEY` | `JINA_API_KEY` |
| Status | Tested end to end | Adapter written and unit-tested; **not yet run against the live API**, so run `check` first |

Two ways to change it, both writing `~/.config/eagle-embed/config.toml`: edit the file and press **Reload from file** in the plugin's Settings, or use **Settings > Embedding model** (provider, model, dimension, base URL, key variable and the key itself, with a Test button). One database holds one embedding space, so after changing the model run `index` again; until then search says nothing is indexed.

## Your data

- Each image is sent **once**, as a **thumbnail (longest side 1024 px)**, to the embedding provider you chose, when you run `index`. Originals never leave your PC. Your search text is sent when you search.
- Use a **paid-tier Gemini key**. Google's free tier may use submitted content to improve its products.
- Vectors live in one SQLite file on your PC (`~/.local/share/eagle-embed/embeddings.db`, about 8 KB per image). Delete it and you lose only the cost of indexing again.
- The search service listens on `127.0.0.1` and refuses any other address. Changing the model needs a token that exists only on your PC.
- The plugins collect nothing and send nothing anywhere except to that local service.

## Develop

```powershell
uv run pytest -q                                      # core: no network, no Eagle needed
cd adapters\eagle-plugin; pnpm test                   # builds the plugin, then runs its checks
cd adapters\flow-launcher; go test ./...
pwsh -NoProfile -File ops\chromium108-check\run.ps1   # lays the plugin out in Eagle's own Chromium 108
pwsh -NoProfile -File ops\package-release.ps1         # builds the two release files
```

Eagle 4.0 runs Electron 22 (Chromium 108), older than your browser. [AGENTS.md](AGENTS.md) lists what that rules out and how the glass UI is kept stable; [docs/solutions](docs/solutions) records mistakes already paid for.

## License

MIT, see [LICENSE](LICENSE). The plugin bundles third-party code and fonts under their own licenses, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The dot-matrix pieces come from [Dots Engine](https://dotsengine.dev), MIT with the Commons Clause: free to use and give away, not to sell.
