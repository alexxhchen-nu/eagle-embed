首个公开版本。

**用一句话（任何语言）或一张图，在你的 Eagle 资料库里找图。** 不会修改你资料库里的任何内容。

## 下载

| 文件 | 说明 |
|---|---|
| `eagle-embed-search-0.1.0.eagleplugin` | Eagle 插件。拖到 Eagle 窗口上，或在插件面板里选"从文件安装"。 |
| `eagle-embed-flow-plugin-0.1.0.zip` | Flow Launcher 插件（输入 `es 复古海报`）。解压到 `%APPDATA%\FlowLauncher\Plugins\EagleEmbedSearch`，重启 Flow Launcher。仅限 Windows x64。 |
| `SHA256SUMS.txt` | 两个文件的校验值。 |

**两个插件都依赖搜索服务**，也就是本仓库里的 Python 工具。请先按[安装说明](https://github.com/alexxhchen-nu/eagle-embed#安装)操作：拿到 API 密钥，运行一次 `index`，再启动 `serve`。

## 已验证的和还没试过的

- 已完整跑通：Gemini Embedding 2 + 真实资料库（924 张图），四种语言的文字搜索，以图搜图，Eagle 4.0 里的 Eagle 插件，以及对着线上服务的 Flow Launcher 插件。
- **Jina 已实现并有单元测试，但从未对真实的 Jina API 跑过。** 依赖它之前先运行 `uv run --script eagle_embed.py check`。
- 仅限 Windows，需要 Eagle 4.0 或更高版本。
- 已提交到 Flow Launcher 插件商店（[PR #833](https://github.com/Flow-Launcher/Flow.Launcher.PluginsManifest/pull/833)，等待审核）。尚未进入 Eagle 插件中心。

## 你的数据

每张图只会以缩略图（长边 1024 像素）的形式发送一次给你选择的嵌入服务商，搜索时你输入的文字也会发送。原图不会离开你的电脑。插件除了本机 `127.0.0.1` 上的服务之外，不会向任何地方发送数据。

## 许可证

MIT。插件内含的第三方代码和字体见 `THIRD_PARTY_NOTICES.md`；点阵部分来自 [Dots Engine](https://dotsengine.dev)（MIT 加 Commons Clause：可免费使用，不可出售）。

---

## English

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
