<p align="center">
  <img src="assets/readme/hero.zh.png" alt="eagle-embed：说出你想要的画面，在 Eagle 资料库里直接找到它。一叠海报卡片上方有一个点阵放大镜。" width="100%">
</p>

<p align="center">
  <b>简体中文</b> &nbsp;·&nbsp; <a href="README.en.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/alexxhchen-nu/eagle-embed/releases/latest"><img src="assets/readme/icons/dots/download.svg" height="18" alt=""> <b>下载</b></a> &nbsp;·&nbsp;
  <a href="#install"><img src="assets/readme/icons/kubai/settings.svg" height="18" alt=""> 安装</a> &nbsp;·&nbsp;
  <a href="#data"><img src="assets/readme/icons/dots/shield.svg" height="18" alt=""> 你的数据</a> &nbsp;·&nbsp;
  <a href="docs/DESIGN.md"><img src="assets/readme/icons/dots/doc.svg" height="18" alt=""> 设计文档</a> &nbsp;·&nbsp;
  <a href="LICENSE">MIT</a>
</p>

**🔎 记得什么就搜什么，不用记得它叫什么。** eagle-embed 按图片"长什么样"来搜你的 [Eagle](https://eagle.cool) 资料库：输入"复古手绘海报"、"retro hand-drawn poster"、"レトロなポスター"，或者给一张你已有的图，找更多像它的。点一下结果，Eagle 就会选中它。

🔒 它只读取，**不会修改、重命名或移动**资料库里的任何东西。

<p align="center">
  <img src="assets/readme/showcase.zh.png" alt="Eagle 里的搜索窗口，深色和浅色两种主题：搜索框、带相似度的结果网格，以及“取消选择”和“在 Eagle 中全选”按钮。" width="100%">
</p>
<p align="center"><sub>🖼️ 真实插件窗口，在 Eagle 自己的 Chromium 里截取，搜索的是作者自己的资料库，结果来自真实检索。为避免转载他人作品，缩略图已做低清模糊处理，仅作示意，版权归原作者。</sub></p>

## <img src="assets/readme/icons/kubai/image.svg" height="28" alt=""> 三种用法

| 在哪用 | 你能得到什么 |
|---|---|
| 🦅 **Eagle 里面** | 插件面板里的搜索窗口。跟随 Eagle 的浅色和深色主题，支持 English、简体中文、繁體中文、日本語。选中一张图点"相似"，就能找更多像它的。 |
| ⚡ **Windows 任意位置** | 在 Flow Launcher 里输入 `es 复古海报`，回车就在 Eagle 里打开。 |
| 🤖 **终端或 AI 助手** | `index`、`search`、`like`、`stats`、`check`、`serve`：两个插件背后是同一个引擎。`skills/eagle-embed` 是给编程助手看的操作手册。 |

🧠 模型由你选：**Gemini Embedding 2**（默认）或 **Jina**，用你自己的 API 密钥，也可以换成你自己的网关地址。在插件的"设置"里或配置文件里都能切换。

<a id="install"></a>
## <img src="assets/readme/icons/kubai/settings.svg" height="28" alt=""> 安装

你需要：Windows、正在运行的 Eagle 4、[uv](https://docs.astral.sh/uv/)，以及一个 [Google AI Studio](https://aistudio.google.com/apikey) 或 [Jina](https://jina.ai/embeddings/) 的 API 密钥。

**1️⃣ 拿到代码和密钥**

```powershell
git clone https://github.com/alexxhchen-nu/eagle-embed
cd eagle-embed
mkdir $HOME\.config\eagle-embed -Force; copy config.example.toml $HOME\.config\eagle-embed\config.toml   # 可选：每一项都有默认值
```

把密钥放进环境变量，或写成 `~/.config/mise/secrets.env` 里的一行。密钥**永远不会**写进配置文件。

```
GEMINI_API_KEY=你的密钥
```

```powershell
uv run --script eagle_embed.py check     # 做三次很小的测试嵌入，证明密钥可用
```

**2️⃣ 给资料库建一次索引**

```powershell
uv run --script eagle_embed.py index
```

大约一百张图花一分钱。以后新增图片后再跑一次，已经做过的会被跳过。

**3️⃣ 启动搜索服务**（两个插件都通过它工作，它只监听你自己的电脑）

```powershell
pwsh -NoProfile -File ops\eagle-embed-serve-task.ps1    # 每次登录自动启动
```

**4️⃣ 装一个前端**，从 [Releases](https://github.com/alexxhchen-nu/eagle-embed/releases/latest) 下载，不需要任何构建工具：

- 🦅 **Eagle 插件**：把 `eagle-embed-search-*.eagleplugin` 拖到 Eagle 上，再打开插件面板选择"向量搜图"。
- ⚡ **Flow Launcher 插件**：把 `eagle-embed-flow-plugin-*.zip` 解压到 `%APPDATA%\FlowLauncher\Plugins\EagleEmbedSearch`，重启 Flow Launcher，输入 `es` 加描述。

想从源码构建：`ops\install-eagle-plugin.ps1`（需要 Node 和 pnpm）和 `ops\install-flow-plugin.ps1`（需要 Go）。

也可以不装插件，直接在终端里搜：

```powershell
uv run --script eagle_embed.py search "复古手绘海报" -k 20
uv run --script eagle_embed.py like <图片 id 或名称的一部分>
```

## <img src="assets/readme/icons/dots/database.svg" height="28" alt=""> 工作原理

<p align="center">
  <img src="assets/readme/how-it-works.zh.svg" alt="一次：Eagle 资料库把缩略图发给 Gemini 或 Jina，得到每张图的向量，存在你电脑上的 embeddings.db 里。每次搜索：本地的 serve 把你的描述转成向量，找出最近的向量，插件在 Eagle 中打开结果。" width="100%">
</p>

搜索是对所有已存向量做精确的点积计算。资料库这个规模下是瞬时完成的，所以没有任何近似索引需要调参。`serve` 的接口、设置和设计取舍见 [docs/DESIGN.md](docs/DESIGN.md)。

## <img src="assets/readme/icons/dots/model.svg" height="28" alt=""> 选择模型

| | Gemini Embedding 2 | Jina |
|---|---|---|
| 默认模型 | `gemini-embedding-2`，1536 维 | `jina-embeddings-v4`，1024 维 |
| 密钥变量 | `GEMINI_API_KEY` | `JINA_API_KEY` |
| 状态 | ✅ 已完整测试 | ⚠️ 适配器已写好并通过单元测试，**还没有在真实接口上跑过**，请先运行 `check` |

两种切换方式，都会写入 `~/.config/eagle-embed/config.toml`：编辑文件后在插件设置里点"从文件重新加载"；或者用"设置 > 嵌入模型"表单（服务商、模型、维度、接口地址、密钥变量名和密钥本身，带"测试"按钮）。一个数据库只存一种嵌入空间，所以换模型后要重新运行 `index`，在那之前搜索会提示没有索引。

<a id="data"></a>
## <img src="assets/readme/icons/dots/shield.svg" height="28" alt=""> 你的数据

- 📤 运行 `index` 时，每张图**只发送一次**，而且是**缩略图（长边 1024 像素）**，发给你选的嵌入服务商。**原图永远不会离开你的电脑。** 搜索时你输入的文字也会发给该服务商。
- 💳 请使用 **Gemini 付费档密钥**。Google 免费档可能会用提交的内容改进其产品。
- 💾 向量存在你电脑上的一个 SQLite 文件里（`~/.local/share/eagle-embed/embeddings.db`，每张图约 8 KB）。删掉它，你只损失重新建索引的那点费用。
- 🔐 搜索服务只监听 `127.0.0.1`，拒绝任何其他地址。修改模型需要一个只存在于你电脑上的令牌。
- 🙅 插件不收集任何数据，除了那个本地服务，也不向任何地方发送内容。

## <img src="assets/readme/icons/dots/chip.svg" height="28" alt=""> 开发

```powershell
uv run pytest -q                                      # 核心：不需要网络，也不需要 Eagle
cd adapters\eagle-plugin; pnpm test                   # 构建插件，再跑它的检查
cd adapters\flow-launcher; go test ./...
pwsh -NoProfile -File ops\chromium108-check\run.ps1   # 在 Eagle 自己的 Chromium 108 里检查插件布局
pwsh -NoProfile -File ops\package-release.ps1         # 构建两个发布文件
```

Eagle 4.0 运行的是 Electron 22（Chromium 108），比你的浏览器旧。[AGENTS.md](AGENTS.md) 列出了它排除了哪些写法，以及玻璃界面是怎么保持稳定的；[docs/solutions](docs/solutions) 记录了已经付过学费的错误。

## <img src="assets/readme/icons/dots/heart.svg" height="28" alt=""> 致谢与引用

这个项目站在下面这些作品上。没有它们就不会是现在的样子，感谢每一位作者：

<table>
<thead><tr><th align="left" valign="middle">用在哪</th><th align="left" valign="middle">作品</th><th align="left" valign="middle">许可证</th></tr></thead>
<tbody>
<tr><td valign="middle" nowrap>🔵 <b>点阵动画和这份文档的点阵图标</b></td><td valign="middle"><a href="https://dotsengine.dev">Dots Engine</a>（Dobroslav Radosavljevič）：点阵引擎，插件里的搜索中（雷达）、出错（叉）、空状态（闪光）三种点阵动画都出自它。文档里的点阵图标是我们<b>按它的风格手绘</b>的，不是它引擎的输出</td><td valign="middle">MIT + Commons Clause（可免费使用和分发，<b>不可出售</b>）</td></tr>
<tr><td valign="middle" nowrap>🎨 <b>所有图标</b></td><td valign="middle"><a href="https://github.com/kubai087/kubai-icons">Kubai Icons</a>（枯白 Kubai087 和贡献者）：插件里用的双色和线性图标，这份文档里的蓝色图标也是</td><td valign="middle">MIT</td></tr>
<tr><td valign="middle" nowrap>🪟 <b>玻璃界面</b></td><td valign="middle"><a href="https://github.com/0kzh/glisse">Glisse</a>（Kelvin Zhang）：窗口、按钮、输入框、开关、分段控件的折射玻璃质感</td><td valign="middle">MIT</td></tr>
<tr><td valign="middle" nowrap>✨ <b>动效组件</b></td><td valign="middle"><a href="https://beui.dev">beUI</a>（Saurabh Chauhan，<a href="https://github.com/starc007/ui-components">源码</a>）：动画徽章、刷新按钮、文字变形、文字揭示、文字微光、提示气泡</td><td valign="middle">MIT</td></tr>
<tr><td valign="middle" nowrap>🧱 <b>组件底座</b></td><td valign="middle"><a href="https://github.com/vercel-labs/ui">@ui-sdk/core 和 @ui-sdk/react</a>（Vercel Labs）：Dots Engine 依赖的原语</td><td valign="middle">Apache-2.0</td></tr>
<tr><td valign="middle" nowrap>🔤 <b>字体</b></td><td valign="middle"><a href="https://github.com/calcom/font">Cal Sans</a>（Cal.com，经由 <a href="https://fontsource.org/fonts/cal-sans">Fontsource</a>）</td><td valign="middle">SIL OFL 1.1</td></tr>
<tr><td valign="middle" nowrap>⚛️ <b>运行时与基础库</b></td><td valign="middle"><a href="https://react.dev">React</a>、<a href="https://motion.dev">Motion</a>（所有动画）、<a href="https://lucide.dev">Lucide</a>（动画徽章里的图标）、<a href="https://floating-ui.com">Floating UI</a>（提示气泡的定位）、<a href="https://github.com/lukeed/clsx">clsx</a>、<a href="https://github.com/dcastil/tailwind-merge">tailwind-merge</a>；构建用 <a href="https://vite.dev">Vite</a> 和 <a href="https://tailwindcss.com">Tailwind CSS</a></td><td valign="middle">MIT / ISC</td></tr>
<tr><td valign="middle" nowrap>🧠 <b>嵌入模型</b></td><td valign="middle"><a href="https://ai.google.dev/gemini-api/docs/embeddings">Google Gemini Embedding 2</a> 和 <a href="https://jina.ai/embeddings/">Jina Embeddings</a>：把图片和文字变成向量</td><td valign="middle">各服务商条款</td></tr>
<tr><td valign="middle" nowrap>🖼️ <b>封面海报图</b></td><td valign="middle">由 Google 的 Gemini 图像模型生成（提示词在 <code>assets/readme/source/hero-prompt.txt</code>）；README 里的截图是真实检索结果，缩略图已模糊处理，版权归原作者</td><td valign="middle">生成内容</td></tr>
<tr><td valign="middle" nowrap>🧪 <b>测试环境</b></td><td valign="middle"><a href="https://www.electronjs.org">Electron</a> 22.3.7：和 Eagle 4.0 同一版 Chromium 108，用来验证布局</td><td valign="middle">MIT</td></tr>
</tbody>
</table>

完整的许可证原文见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)，随插件一起分发。

## <img src="assets/readme/icons/kubai/check.svg" height="28" alt=""> 许可证

MIT，见 [LICENSE](LICENSE)。插件打包了第三方代码和字体，各自保留自己的许可证（见上表和 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)）。点阵部分来自 [Dots Engine](https://dotsengine.dev)，是 MIT 加 Commons Clause：可以免费使用和分发，但不能出售。
