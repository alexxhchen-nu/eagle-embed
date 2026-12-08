**用一句话或一张图，在你的 Eagle 资料库里找图。** 这个版本加入手动"索引新图片"按钮。

## 新增

- **"索引新图片"按钮**：在搜索框旁、"已索引"数量的左边。点一下就为你新添加的图片建立索引，不用开终端。
  - 运行中显示"正在嵌入 12 / 40"和进度条；完成后显示"已添加 N 张新图"或"没有新图"。
  - 出错时给出明确原因，例如 Eagle 没有响应、嵌入服务商拒绝了请求。
  - 与命令行、自动监听共用同一把锁，同时触发也不会重复嵌入。
- 服务新增两个需要令牌的接口：`POST /index`、`GET /index/status`。
- `index` 命令现在有跨进程锁，同时运行的第二个会排队等待。

## 升级

- Eagle 插件：从下面的文件重新安装即可覆盖。
- Flow Launcher 插件没有功能变化，版本号跟随 Eagle 插件。
- **配套的搜索服务需要更新**（`git pull`，然后重启 `serve`），否则按钮会提示服务不支持。

## Downloads

| File | What it is |
|---|---|
| `eagle-embed-search-0.1.1.eagleplugin` | The Eagle plugin. Drag it onto Eagle, or open the plugin panel and install from file. |
| `eagle-embed-flow-plugin-0.1.1.zip` | The Flow Launcher plugin (`es retro poster`). Unzip into `%APPDATA%\FlowLauncher\Plugins\EagleEmbedSearch`, restart Flow Launcher. Windows x64. |
| `SHA256SUMS.txt` | Checksums for both. |

**Both plugins need the search service**, which is the Python tool in this repository. Follow [Install](https://github.com/alexxhchen-nu/eagle-embed#install) first: get an API key, run `index` once, start `serve`.


---

## English

**Find images in your Eagle library by describing them or by example.** This release adds a manual "Index new images" button.

## What is new

- **"Index new images" button**, next to the indexed count in the search bar. One click embeds the images you added since the last run, with no terminal.
  - While it runs: "Embedding 12 / 40" with a progress bar. When it ends: "Added N new images" or "Nothing new".
  - Failures say why, for example Eagle is not answering or the embedding provider refused the request.
  - It shares one lock with the command line and the library watcher, so triggers that overlap never embed twice.
- Two new token-protected service routes: `POST /index` and `GET /index/status`.
- The `index` command now holds a cross-process lock; a second one started at the same time waits its turn.

## Upgrading

- Eagle plugin: install the file below over the old one.
- The Flow Launcher plugin has no functional change; its version follows the Eagle plugin.
- **Update the search service too** (`git pull`, then restart `serve`), or the button reports that the service does not support it.

## Downloads

| File | What it is |
|---|---|
| `eagle-embed-search-0.1.1.eagleplugin` | The Eagle plugin. Drag it onto Eagle, or open the plugin panel and install from file. |
| `eagle-embed-flow-plugin-0.1.1.zip` | The Flow Launcher plugin (`es retro poster`). Unzip into `%APPDATA%\FlowLauncher\Plugins\EagleEmbedSearch`, restart Flow Launcher. Windows x64. |
| `SHA256SUMS.txt` | Checksums for both. |

**Both plugins need the search service**, which is the Python tool in this repository. Follow [Install](https://github.com/alexxhchen-nu/eagle-embed#install) first: get an API key, run `index` once, start `serve`.

Same checks and limits as v0.1.0: see the [v0.1.0 notes](https://github.com/alexxhchen-nu/eagle-embed/releases/tag/v0.1.0).
