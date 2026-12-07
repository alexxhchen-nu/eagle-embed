<p align="center">
  <img src="assets/readme/hero.svg" alt="eagle-embed: describe an image, find it in your Eagle library" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-5b86ff?style=flat-square"></a>
  <img alt="Eagle 4" src="https://img.shields.io/badge/Eagle-4.0%2B-5b86ff?style=flat-square">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%2F11-5b86ff?style=flat-square">
  <img alt="Gemini and Jina" src="https://img.shields.io/badge/embeddings-Gemini%20%C2%B7%20Jina-5b86ff?style=flat-square">
</p>

**eagle-embed** finds images in your [Eagle](https://eagle.cool) library by what they look like. Type "retro hand-drawn poster" (or 复古手绘海报, or レトロなポスター), or point at an image and ask for more like it. Results open in Eagle.

It works with the images you already have. Nothing in your library is changed, renamed or moved.

<p align="center">
  <img src="docs/assets/screenshot-search-dark.png" alt="The search window inside Eagle, dark theme: a search box and a grid of results with similarity scores" width="49%">
  <img src="docs/assets/screenshot-search-light.png" alt="The same window, light theme" width="49%">
</p>
<p align="center"><sub>Screenshots use generated demo images, not a real library.</sub></p>

## What you get

| | |
|---|---|
| **Eagle plugin** | A search window inside Eagle. Dark and light, follows Eagle's theme, speaks English, 简体中文, 繁體中文 and 日本語. Click a result to select it in Eagle; "similar" finds more like it. |
| **Flow Launcher plugin** | Type `es retro poster` anywhere on Windows. Enter opens the image in Eagle. |
| **Command line** | `index`, `search`, `like`, `stats`, `check`, `serve`. The same engine the plugins use. |

You choose the embedding model: **Gemini Embedding 2** (default) or **Jina**, with your own API key and, if you like, your own gateway URL. Switch it from the plugin's Settings or from a config file.

## Install

You need Windows, Eagle 4 (running), [uv](https://docs.astral.sh/uv/), and an API key from [Google AI Studio](https://aistudio.google.com/apikey) or [Jina](https://jina.ai/embeddings/).

**1. Get the code and set your key**

```powershell
git clone https://github.com/alexxhchen-nu/eagle-embed
cd eagle-embed
mkdir $HOME\.config\eagle-embed -Force; copy config.example.toml $HOME\.config\eagle-embed\config.toml   # optional: every value has a default
```

Put the key where the tool reads it, as an environment variable or a line in `~/.config/mise/secrets.env`:

```
GEMINI_API_KEY=your-key
```

The key is never written to the config file. Check that it works (three tiny test embeddings):

```powershell
uv run --script eagle_embed.py check
```

**2. Index your library**

```powershell
uv run --script eagle_embed.py index
```

About a cent for a hundred images. Run it again whenever you add images: it skips everything already done.

**3. Start the search service** (the plugins talk to it; it listens on your PC only)

```powershell
pwsh -NoProfile -File ops\eagle-embed-serve-task.ps1    # starts it at every logon
```

**4. Add a front end**

Download from [Releases](https://github.com/alexxhchen-nu/eagle-embed/releases/latest); no build tools needed:

- **Eagle plugin**: drag `eagle-embed-search-*.eagleplugin` onto Eagle (or install it from the plugin panel), then open the plugin panel and choose *Embed Search*.
- **Flow Launcher plugin**: unzip `eagle-embed-flow-plugin-*.zip` into `%APPDATA%\FlowLauncher\Plugins\EagleEmbedSearch`, then restart Flow Launcher. Type `es` and a description.

Or build them from your clone: `pwsh -NoProfile -File ops\install-eagle-plugin.ps1` (needs Node and pnpm) and `pwsh -NoProfile -File ops\install-flow-plugin.ps1` (needs Go).

Or use the command line directly:

```powershell
uv run --script eagle_embed.py search "retro hand-drawn poster" -k 20
uv run --script eagle_embed.py like <item id or part of a name>
```

## Choose a model

| | Gemini Embedding 2 | Jina |
|---|---|---|
| Default model | `gemini-embedding-2`, 1536 dimensions | `jina-embeddings-v4`, 1024 dimensions |
| Key variable | `GEMINI_API_KEY` | `JINA_API_KEY` |
| Status | Tested end to end | Adapter written and unit-tested; not yet run against the live API, so run `check` first |

Two ways to change it, both writing `~/.config/eagle-embed/config.toml`: edit the file, then press **Reload from file** in the plugin's Settings; or use the plugin's **Settings > Embedding model** form (provider, model, dimension, base URL, key variable and the key itself, with a Test button). One database holds one embedding space, so after changing the model run `index` again; until then search says nothing is indexed.

## Your data

- Each image is sent as a **thumbnail (longest side 1024 px)** to the embedding provider you chose, once, when you run `index`. Originals never leave your PC. Your search text is sent when you search.
- Use a **paid-tier Gemini key**. Google's free tier may use submitted content to improve its products.
- Vectors are stored in one SQLite file on your PC (`~/.local/share/eagle-embed/embeddings.db` by default, about 8 KB per image). Delete it and nothing is lost but the cost of indexing again.
- The search service listens on `127.0.0.1` only and refuses any other address. Changing the model needs a token that only exists on your PC.
- The plugins collect nothing and send nothing anywhere except to that local service.

## How it works

```mermaid
flowchart LR
  E[Eagle library] -->|thumbnails| I[index]
  I -->|image| M[Gemini or Jina]
  M -->|vector| S[(embeddings.db)]
  Q[your words or an image] --> V[serve on 127.0.0.1]
  V -->|text| M
  V -->|nearest vectors| S
  V --> P[Eagle plugin and Flow Launcher]
  P -->|eagle://item/id| E
```

Search is an exact dot product over all vectors, which is instant at library scale, so there is no approximate index to tune. Architecture, the `serve` interface and the settings reference are in [docs/DESIGN.md](docs/DESIGN.md).

## Develop

```powershell
uv run pytest -q                                # core: no network, no Eagle needed
cd adapters\eagle-plugin; pnpm test             # builds the plugin, then runs its checks
cd adapters\flow-launcher; go test ./...
pwsh -NoProfile -File ops\chromium108-check\run.ps1   # lays the plugin out in Eagle's own Chromium 108
```

Eagle 4.0 runs Electron 22 (Chromium 108), which is older than your browser. [AGENTS.md](AGENTS.md) lists what that rules out and how the plugin's glass UI is kept stable; [docs/solutions](docs/solutions) records the mistakes already paid for. `skills/eagle-embed` is a manual that lets a coding agent run the tool.

## License

MIT, see [LICENSE](LICENSE). The plugin bundles third-party code and fonts under their own licenses, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The animated dot-matrix pieces come from [Dots Engine](https://dotsengine.dev), which is MIT with the Commons Clause: free to use and to give away, not to sell.
