First public release.

**Find images in your Eagle library by describing them** (any language) **or by example.** Nothing in your library is changed.

## Downloads

| File | What it is |
|---|---|
| `eagle-embed-search-0.1.0.eagleplugin` | The Eagle plugin. Drag it onto Eagle, or open the plugin panel and install from file. |
| `eagle-embed-flow-plugin-0.1.0.zip` | The Flow Launcher plugin (`es retro poster`). Unzip into `%APPDATA%\FlowLauncher\Plugins\EagleEmbedSearch`, restart Flow Launcher. Windows x64. |
| `SHA256SUMS.txt` | Checksums for both. |

**Both plugins need the search service**, which is the Python tool in this repository. Follow [Install](https://github.com/alexxhchen-nu/eagle-embed#install) first: get an API key, run `index` once, start `serve`.

## What works, and what has not been tried

- Tested end to end: Gemini Embedding 2 on a real library (924 images), search by text in four languages, search by example, the Eagle plugin in Eagle 4.0, the Flow Launcher plugin against the live service.
- **Jina is implemented and unit-tested but has never run against the live Jina API.** Run `uv run --script eagle_embed.py check` before relying on it.
- Windows only. Eagle 4.0 or newer.
- Submitted to the Flow Launcher plugin store ([PR #833](https://github.com/Flow-Launcher/Flow.Launcher.PluginsManifest/pull/833), awaiting review). Not yet in the Eagle Plugin Center.

## Your data

Each image is sent once, as a thumbnail (longest side 1024 px), to the embedding provider you choose. Your search text is sent when you search. Originals never leave your PC. The plugins send nothing anywhere except to the local service on `127.0.0.1`.

## Licenses

MIT. The plugin bundles third-party code and fonts listed in `THIRD_PARTY_NOTICES.md`; the dot-matrix pieces are from [Dots Engine](https://dotsengine.dev) (MIT with the Commons Clause: free to use, not to sell).
