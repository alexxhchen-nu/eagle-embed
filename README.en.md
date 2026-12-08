<p align="center">
  <img src="assets/readme/hero.en.png" alt="eagle-embed: describe the image you mean and find it in your Eagle library. A dot-matrix magnifier over a fan of poster cards." width="100%">
</p>

<p align="center">
  <a href="README.md">简体中文</a> &nbsp;·&nbsp; <b>English</b>
</p>

<p align="center">
  <a href="https://github.com/alexxhchen-nu/eagle-embed/releases/latest"><img src="assets/readme/icons/dots/download.svg" height="18" alt=""> <b>Download</b></a> &nbsp;·&nbsp;
  <a href="#install"><img src="assets/readme/icons/kubai/settings.svg" height="18" alt=""> Install</a> &nbsp;·&nbsp;
  <a href="#data"><img src="assets/readme/icons/dots/shield.svg" height="18" alt=""> Your data</a> &nbsp;·&nbsp;
  <a href="docs/DESIGN.md"><img src="assets/readme/icons/dots/doc.svg" height="18" alt=""> Design</a> &nbsp;·&nbsp;
  <a href="LICENSE">MIT</a>
</p>

**🔎 Type what you remember, not what you named it.** eagle-embed searches your [Eagle](https://eagle.cool) library by what the images look like: "retro hand-drawn poster", "复古手绘海报", "レトロなポスター", or an image you already have and want more of. Click a result and Eagle selects it.

🔒 It only reads. Nothing in your library is **changed, renamed or moved**.

<p align="center">
  <img src="assets/readme/showcase.en.png" alt="The search window inside Eagle, dark and light theme: a search box, a similarity-scored grid of results, and buttons to clear the selection or select all in Eagle." width="100%">
</p>
<p align="center"><sub>🖼️ The real plugin window, captured in Eagle's own Chromium, searching the author's own library with real results. To avoid republishing other people's work, the thumbnails are reduced to a blur and are illustrative only; copyright stays with the original artists.</sub></p>

## <img src="assets/readme/icons/kubai/image.svg" height="28" alt=""> Three ways in

| Where | What you get |
|---|---|
| 🦅 **Inside Eagle** | A search window in the plugin panel. Follows Eagle's light and dark theme, and speaks English, 简体中文, 繁體中文 and 日本語. "Similar" finds more like the selected image. |
| ⚡ **Anywhere on Windows** | In Flow Launcher, type `es retro poster`. Enter opens the image in Eagle. |
| 🤖 **From a terminal or an agent** | `index`, `search`, `like`, `stats`, `check`, `serve`: the same engine behind both plugins. `skills/eagle-embed` is a manual for a coding agent. |

🧠 You pick the model, **Gemini Embedding 2** (default) or **Jina**, with your own API key and, if you like, your own gateway URL. Switch it in the plugin's Settings or in a config file.

<a id="install"></a>
## <img src="assets/readme/icons/kubai/settings.svg" height="28" alt=""> Install

You need Windows, Eagle 4 (running), [uv](https://docs.astral.sh/uv/), and an API key from [Google AI Studio](https://aistudio.google.com/apikey) or [Jina](https://jina.ai/embeddings/).

**1️⃣ Get the code and your key**

```powershell
git clone https://github.com/alexxhchen-nu/eagle-embed
cd eagle-embed
mkdir $HOME\.config\eagle-embed -Force; copy config.example.toml $HOME\.config\eagle-embed\config.toml   # optional: every value has a default
```

Put the key in an environment variable, or as a line in `~/.config/mise/secrets.env`. It is **never** written to the config file.

```
GEMINI_API_KEY=your-key
```

```powershell
uv run --script eagle_embed.py check     # three tiny test embeddings; proves the key works
```

**2️⃣ Index your library, once**

```powershell
uv run --script eagle_embed.py index
```

About a cent for a hundred images. Run it again after you add images: it skips everything already done.

**3️⃣ Start the search service** (the plugins talk to it; it listens on your PC only)

```powershell
pwsh -NoProfile -File ops\eagle-embed-serve-task.ps1    # starts it at every logon
```

**4️⃣ Add a front end**, from [Releases](https://github.com/alexxhchen-nu/eagle-embed/releases/latest) (no build tools needed):

- 🦅 **Eagle plugin**: drag `eagle-embed-search-*.eagleplugin` onto Eagle, then open the plugin panel and choose *Embed Search*.
- ⚡ **Flow Launcher plugin**: unzip `eagle-embed-flow-plugin-*.zip` into `%APPDATA%\FlowLauncher\Plugins\EagleEmbedSearch` and restart Flow Launcher. Type `es` and a description.

Building from source instead: `ops\install-eagle-plugin.ps1` (needs Node and pnpm) and `ops\install-flow-plugin.ps1` (needs Go).

Or skip the plugins and search from the terminal:

```powershell
uv run --script eagle_embed.py search "retro hand-drawn poster" -k 20
uv run --script eagle_embed.py like <item id or part of a name>
```

## <img src="assets/readme/icons/dots/database.svg" height="28" alt=""> How it works

<p align="center">
  <img src="assets/readme/how-it-works.en.svg" alt="Once: your Eagle library sends thumbnails to Gemini or Jina, which return a vector per image that is stored in embeddings.db on your PC. Every search: your words are embedded by the local serve process, the nearest vectors are found, and the plugin opens the match in Eagle." width="100%">
</p>

Search is an exact dot product over every stored vector. At library scale that is instant, so there is no approximate index to tune. The `serve` interface, settings and decisions are in [docs/DESIGN.md](docs/DESIGN.md).

## <img src="assets/readme/icons/dots/model.svg" height="28" alt=""> Choose a model

| | Gemini Embedding 2 | Jina |
|---|---|---|
| Default model | `gemini-embedding-2`, 1536 dimensions | `jina-embeddings-v4`, 1024 dimensions |
| Key variable | `GEMINI_API_KEY` | `JINA_API_KEY` |
| Status | ✅ Tested end to end | ⚠️ Adapter written and unit-tested; **not yet run against the live API**, so run `check` first |

Two ways to change it, both writing `~/.config/eagle-embed/config.toml`: edit the file and press **Reload from file** in the plugin's Settings, or use **Settings > Embedding model** (provider, model, dimension, base URL, key variable and the key itself, with a Test button). One database holds one embedding space, so after changing the model run `index` again; until then search says nothing is indexed.

<a id="data"></a>
## <img src="assets/readme/icons/dots/shield.svg" height="28" alt=""> Your data

- 📤 Each image is sent **once**, as a **thumbnail (longest side 1024 px)**, to the embedding provider you chose, when you run `index`. **Originals never leave your PC.** Your search text is sent when you search.
- 💳 Use a **paid-tier Gemini key**. Google's free tier may use submitted content to improve its products.
- 💾 Vectors live in one SQLite file on your PC (`~/.local/share/eagle-embed/embeddings.db`, about 8 KB per image). Delete it and you lose only the cost of indexing again.
- 🔐 The search service listens on `127.0.0.1` and refuses any other address. Changing the model needs a token that exists only on your PC.
- 🙅 The plugins collect nothing and send nothing anywhere except to that local service.

## <img src="assets/readme/icons/dots/chip.svg" height="28" alt=""> Develop

```powershell
uv run pytest -q                                      # core: no network, no Eagle needed
cd adapters\eagle-plugin; pnpm test                   # builds the plugin, then runs its checks
cd adapters\flow-launcher; go test ./...
pwsh -NoProfile -File ops\chromium108-check\run.ps1   # lays the plugin out in Eagle's own Chromium 108
pwsh -NoProfile -File ops\package-release.ps1         # builds the two release files
```

Eagle 4.0 runs Electron 22 (Chromium 108), older than your browser. [AGENTS.md](AGENTS.md) lists what that rules out and how the glass UI is kept stable; [docs/solutions](docs/solutions) records mistakes already paid for.

## <img src="assets/readme/icons/dots/heart.svg" height="28" alt=""> Credits and references

This project stands on the work below. It would not look like this without it, and thanks go to every author:

<table>
<thead><tr><th align="left" valign="middle">Used for</th><th align="left" valign="middle">Work</th><th align="left" valign="middle">License</th></tr></thead>
<tbody>
<tr><td valign="middle" nowrap>🔵 <b>Dot-matrix animations and this page's dot icons</b></td><td valign="middle"><a href="https://dotsengine.dev">Dots Engine</a> (Dobroslav Radosavljevič): the dot-matrix engine. The plugin's searching (radar), error (cross) and empty-state (sparkle) animations come from it. The dot icons on this page are <b>hand-drawn in its style</b>, not output of its engine</td><td valign="middle">MIT + Commons Clause (free to use and give away, <b>not to sell</b>)</td></tr>
<tr><td valign="middle" nowrap>🎨 <b>All icons</b></td><td valign="middle"><a href="https://github.com/kubai087/kubai-icons">Kubai Icons</a> (Kubai087 and contributors): the duotone and line icons in the plugin, and the blue icons on this page</td><td valign="middle">MIT</td></tr>
<tr><td valign="middle" nowrap>🪟 <b>The glass UI</b></td><td valign="middle"><a href="https://github.com/0kzh/glisse">Glisse</a> (Kelvin Zhang): the refractive glass of the window, buttons, input, switch and segmented control</td><td valign="middle">MIT</td></tr>
<tr><td valign="middle" nowrap>✨ <b>Motion components</b></td><td valign="middle"><a href="https://beui.dev">beUI</a> (Saurabh Chauhan, <a href="https://github.com/starc007/ui-components">source</a>): animated badge, refresh button, text morph, text reveal, text shimmer, tooltip</td><td valign="middle">MIT</td></tr>
<tr><td valign="middle" nowrap>🧱 <b>Component base</b></td><td valign="middle"><a href="https://github.com/vercel-labs/ui">@ui-sdk/core and @ui-sdk/react</a> (Vercel Labs): the primitives Dots Engine builds on</td><td valign="middle">Apache-2.0</td></tr>
<tr><td valign="middle" nowrap>🔤 <b>Font</b></td><td valign="middle"><a href="https://github.com/calcom/font">Cal Sans</a> (Cal.com, via <a href="https://fontsource.org/fonts/cal-sans">Fontsource</a>)</td><td valign="middle">SIL OFL 1.1</td></tr>
<tr><td valign="middle" nowrap>⚛️ <b>Runtime and libraries</b></td><td valign="middle"><a href="https://react.dev">React</a>, <a href="https://motion.dev">Motion</a> (all animation), <a href="https://lucide.dev">Lucide</a> (icons in the animated badge), <a href="https://floating-ui.com">Floating UI</a> (tooltip placement), <a href="https://github.com/lukeed/clsx">clsx</a>, <a href="https://github.com/dcastil/tailwind-merge">tailwind-merge</a>; built with <a href="https://vite.dev">Vite</a> and <a href="https://tailwindcss.com">Tailwind CSS</a></td><td valign="middle">MIT / ISC</td></tr>
<tr><td valign="middle" nowrap>🧠 <b>Embedding models</b></td><td valign="middle"><a href="https://ai.google.dev/gemini-api/docs/embeddings">Google Gemini Embedding 2</a> and <a href="https://jina.ai/embeddings/">Jina Embeddings</a>: turn images and text into vectors</td><td valign="middle">each provider's terms</td></tr>
<tr><td valign="middle" nowrap>🖼️ <b>Cover poster art</b></td><td valign="middle">Generated with Google's Gemini image model (prompt in <code>assets/readme/source/hero-prompt.txt</code>); the screenshots in this README are real search results with the thumbnails blurred; copyright stays with the original artists</td><td valign="middle">generated</td></tr>
<tr><td valign="middle" nowrap>🧪 <b>Test environment</b></td><td valign="middle"><a href="https://www.electronjs.org">Electron</a> 22.3.7: the same Chromium 108 as Eagle 4.0, used to verify the layout</td><td valign="middle">MIT</td></tr>
</tbody>
</table>

Full license texts are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), shipped inside the plugin.

## <img src="assets/readme/icons/kubai/check.svg" height="28" alt=""> License

MIT, see [LICENSE](LICENSE). The plugin bundles third-party code and fonts under their own licenses (table above and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)). The dot-matrix pieces come from [Dots Engine](https://dotsengine.dev), MIT with the Commons Clause: free to use and give away, not to sell.
