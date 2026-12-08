# Eagle Plugin Center listing (v0.1.2)

Copy for the submission form. Limits come from Eagle's Review Criteria (Store Listing Copy): name at most 30 characters and 6 words,
short description at most 200 characters in English and 100 in Simplified Chinese. `ops/package-release.ps1` builds the file to upload;
`docs/assets/store/cover-<locale>.png` are the covers (the real window, one per locale, with real search results whose thumbnails are blurred to 16 px so no artwork is recognisable; names are neutral).

Support contact: https://github.com/alexxhchen-nu/eagle-embed/issues

## Notes for the reviewer (paste into the submission notes)

The plugin is a front end for a local search service, so a reviewer needs three things: the service, an embedding key, and a few images.
Nothing here is inside the package; the package contains no key, no account and no user data.

1. Install `uv` (https://docs.astral.sh/uv/) and clone https://github.com/alexxhchen-nu/eagle-embed (Windows, Eagle 4.0 or newer, Eagle running).
2. Put the review key in `~/.config/mise/secrets.env` as `GEMINI_API_KEY=<key from the submission page>`. The key is restricted to Google's Generative Language API (the narrowest scope Google offers), sits in a project with a budget alert, and will be deleted after review.
3. From the cloned folder run `uv run --script eagle_embed.py index --limit 20` (embeds 20 images, costs well under one cent), then `uv run --script eagle_embed.py serve` and leave it running.
4. Open Embed Search in Eagle. The status chip shows how many images are indexed; "Index new images" next to it embeds anything added later (add an image in Eagle, press it, and the count goes up). Type a sentence ("a red poster") and press Enter: results appear; click one and it is selected in Eagle. Select an item in Eagle and use "Similar" for search by example.
5. Without step 3's `serve` the plugin shows "service not running" with a link to the install steps; it does not hang or crash.
6. Settings (gear icon) > Model: change provider, model or key, press Test connection, then Save. Keys typed there go to `secrets.env`, never to the config file.

Disclosure: the plugin only talks to `127.0.0.1:8737`. The service sends image thumbnails and search text to Google (or Jina), which is stated in the listing above.

## en

**Name:** Embed Search

**Short description:** Find images in your library by describing them, in any language, or by example. Uses an embedding model with your own API key.

**Introduction**

Embed Search finds images in your Eagle library by what they look like. Type "retro hand-drawn poster" in any language, or select an item and choose "similar", and the closest images appear. Click a result to select it in Eagle. It never changes, renames, moves or deletes your items.

**Before you start (this plugin needs more than Eagle):**

1. Install the companion search service from https://github.com/alexxhchen-nu/eagle-embed (Windows, needs uv). It indexes your library and answers the plugin on 127.0.0.1:8737. The plugin shows a clear message and a link when the service is not running.
2. Get an API key from Google AI Studio (Gemini Embedding 2, the default) or Jina, and put it in an environment variable or `~/.config/mise/secrets.env`. A paid-tier Gemini key is recommended: Google's free tier may use submitted content to improve its products.
3. Index your library once: press "Index new images" in the plugin's search bar (or run `uv run --script eagle_embed.py index`). Indexing costs about one cent per hundred images. Press it again whenever you add images; it skips everything already done.

**What is sent where:** during indexing, each image is sent as a thumbnail (longest side 1024 px) to the embedding provider you chose, once. Your search text is sent to that provider when you search. Originals are never sent. The plugin itself only talks to the local service on your own PC; it sends nothing to the internet and collects no analytics.

**What it reads and writes:** the plugin reads one file, `~/.config/eagle-embed/serve.token`, so it can change the model settings through the local service. It writes nothing in your Eagle library. "Index new images" asks the local service to read your library through Eagle's local API and store the resulting vectors in the service's own database (`~/.local/share/eagle-embed/embeddings.db` by default). Settings you save in the plugin go to `~/.config/eagle-embed/config.toml`; an API key you type goes to `~/.config/mise/secrets.env`, never into the config file.

**Languages:** English, 简体中文, 繁體中文, 日本語. Follows Eagle's light and dark theme. Windows only for now.

**Model:** Gemini Embedding 2 is tested end to end. Jina is implemented and unit-tested but has not yet been run against the live Jina API.

**Changelog:** New "Index new images" button next to the indexed count: embeds images you added since the last run, with progress and clear errors, without a terminal.

## zh_CN

**名称：** 向量搜图

**简短描述：** 用文字描述（任何语言）或以图搜图，在资料库里找到想要的图片。使用你自己的 API 密钥调用嵌入模型。

**介绍**

向量搜图按图片的"样子"在 Eagle 资料库里查找。用任何语言输入"复古手绘海报"，或选中一张图点"相似"，最接近的图片就会出现。点击结果即可在 Eagle 中选中它。它不会修改、重命名、移动或删除你的任何素材。

**开始之前（这个插件除了 Eagle 还需要别的东西）：**

1. 从 https://github.com/alexxhchen-nu/eagle-embed 安装配套的搜索服务（Windows，需要 uv）。它负责给资料库建立索引，并在 127.0.0.1:8737 上响应插件。服务没有运行时，插件会给出明确提示和链接。
2. 在 Google AI Studio（Gemini Embedding 2，默认）或 Jina 申请 API 密钥，放进环境变量或 `~/.config/mise/secrets.env`。建议使用 Gemini 付费档密钥：Google 免费档可能会用提交的内容改进其产品。
3. 给资料库建立一次索引：点插件搜索栏里的"索引新图片"（或运行 `uv run --script eagle_embed.py index`）。建立索引大约每一百张图花一分钱。之后添加了新图，再点一次即可，已经做过的会自动跳过。

**数据会发到哪里：** 建立索引时，每张图只会以缩略图（长边 1024 像素）的形式发送一次给你选的嵌入服务商。搜索时，你输入的文字会发给该服务商。原图不会发送。插件本身只和你电脑上的本地服务通信，不向互联网发送任何内容，也不做统计。

**读写了什么：** 插件只读取一个文件 `~/.config/eagle-embed/serve.token`，用来通过本地服务修改模型设置。它不会往 Eagle 资料库里写入任何东西。"索引新图片"会让本地服务通过 Eagle 的本地接口读取你的资料库，并把生成的向量存进服务自己的数据库（默认 `~/.local/share/eagle-embed/embeddings.db`）。你在插件里保存的设置写入 `~/.config/eagle-embed/config.toml`；你输入的 API 密钥写入 `~/.config/mise/secrets.env`，绝不写进配置文件。

**语言：** English、简体中文、繁體中文、日本語。跟随 Eagle 的浅色与深色主题。目前仅支持 Windows。

**模型：** Gemini Embedding 2 已完整测试。Jina 已实现并通过单元测试，但还没有在真实的 Jina 接口上跑过。

**更新日志：** 搜索框旁新增"索引新图片"按钮：不用开终端，就能为新添加的图片建立索引，并显示进度和明确的错误提示。

## zh_TW

**名稱：** 向量搜圖

**簡短描述：** 用文字描述（任何語言）或以圖搜圖，在資料庫裡找到想要的圖片。使用你自己的 API 金鑰呼叫嵌入模型。

**介紹**

向量搜圖依圖片的「樣子」在 Eagle 資料庫裡尋找。用任何語言輸入「復古手繪海報」，或選取一張圖按「相似」，最接近的圖片就會出現。點擊結果即可在 Eagle 中選取它。它不會修改、重新命名、移動或刪除你的任何素材。

**開始之前（這個外掛除了 Eagle 還需要其他東西）：**

1. 從 https://github.com/alexxhchen-nu/eagle-embed 安裝配套的搜尋服務（Windows，需要 uv）。它負責替資料庫建立索引，並在 127.0.0.1:8737 回應外掛。服務沒有執行時，外掛會顯示明確的提示與連結。
2. 在 Google AI Studio（Gemini Embedding 2，預設）或 Jina 申請 API 金鑰，放進環境變數或 `~/.config/mise/secrets.env`。建議使用 Gemini 付費方案的金鑰：Google 免費方案可能會使用提交的內容來改進其產品。
3. 替資料庫建立一次索引：按外掛搜尋列裡的「索引新圖片」（或執行 `uv run --script eagle_embed.py index`）。建立索引大約每一百張圖花一分錢。之後新增了圖片，再按一次即可，已經做過的會自動跳過。

**資料會送到哪裡：** 建立索引時，每張圖只會以縮圖（長邊 1024 像素）的形式送出一次給你選的嵌入服務商。搜尋時，你輸入的文字會送給該服務商。原圖不會送出。外掛本身只和你電腦上的本機服務通訊，不會向網際網路傳送任何內容，也不做統計。

**讀寫了什麼：** 外掛只讀取一個檔案 `~/.config/eagle-embed/serve.token`，用來透過本機服務修改模型設定。它不會在 Eagle 資料庫裡寫入任何東西。「索引新圖片」會讓本機服務透過 Eagle 的本機介面讀取你的資料庫，並把產生的向量存進服務自己的資料庫（預設 `~/.local/share/eagle-embed/embeddings.db`）。你在外掛裡儲存的設定會寫入 `~/.config/eagle-embed/config.toml`；你輸入的 API 金鑰寫入 `~/.config/mise/secrets.env`，絕不寫進設定檔。

**語言：** English、简体中文、繁體中文、日本語。跟隨 Eagle 的淺色與深色主題。目前僅支援 Windows。

**模型：** Gemini Embedding 2 已完整測試。Jina 已實作並通過單元測試，但尚未在真實的 Jina 介面上執行過。

**更新日誌：** 搜尋框旁新增「索引新圖片」按鈕：不用開終端機，就能為新增的圖片建立索引，並顯示進度與明確的錯誤提示。

## ja_JP

**名前:** ベクトル検索

**短い説明:** 画像を言葉（どの言語でも）または例の画像で探せます。ご自身の API キーで埋め込みモデルを呼び出します。

**紹介**

ベクトル検索は、Eagle ライブラリの画像を「見た目」で探します。どの言語でも「レトロな手描きポスター」のように入力するか、アイテムを選んで「類似」を押すと、近い画像が表示されます。結果をクリックすると Eagle でそのアイテムが選択されます。アイテムを変更・名前変更・移動・削除することはありません。

**使い始める前に（このプラグインは Eagle 以外にも必要なものがあります）:**

1. https://github.com/alexxhchen-nu/eagle-embed から付属の検索サービスをインストールします（Windows、uv が必要）。ライブラリのインデックスを作り、127.0.0.1:8737 でプラグインに応答します。サービスが動いていないときは、プラグインが分かりやすいメッセージとリンクを表示します。
2. Google AI Studio（Gemini Embedding 2、既定）または Jina で API キーを取得し、環境変数または `~/.config/mise/secrets.env` に設定します。Gemini は有料プランのキーを推奨します。無料プランでは、送信した内容が Google の製品改善に使われる場合があります。
3. ライブラリのインデックスを一度作ります。プラグインの検索バーにある「新しい画像をインデックス」を押します（または `uv run --script eagle_embed.py index` を実行）。費用は画像 100 枚あたり約 1 円です。画像を追加したら、もう一度押すだけです。処理済みの画像は自動でスキップされます。

**データの送信先:** インデックス作成時、各画像は縮小画像（長辺 1024 px）として、選んだ埋め込みプロバイダーに一度だけ送られます。検索時には、入力した文字がそのプロバイダーに送られます。元の画像は送信されません。プラグイン自体は、お使いの PC 上のローカルサービスとだけ通信し、インターネットへは何も送らず、解析も行いません。

**読み書きするもの:** プラグインが読むファイルは `~/.config/eagle-embed/serve.token` の 1 つだけで、ローカルサービス経由でモデル設定を変更するために使います。Eagle ライブラリには何も書き込みません。「新しい画像をインデックス」を押すと、ローカルサービスが Eagle のローカル API 経由でライブラリを読み取り、生成したベクトルをサービス自身のデータベース（既定は `~/.local/share/eagle-embed/embeddings.db`）に保存します。プラグインで保存した設定は `~/.config/eagle-embed/config.toml` に、入力した API キーは `~/.config/mise/secrets.env` に保存され、設定ファイルには書かれません。

**言語:** English、简体中文、繁體中文、日本語。Eagle のライトテーマとダークテーマに追従します。現在は Windows のみ対応です。

**モデル:** Gemini Embedding 2 は一通り動作確認済みです。Jina は実装と単体テストが済んでいますが、実際の Jina API ではまだ動かしていません。

**変更履歴:** 検索ボックスの横に「新しい画像をインデックス」ボタンを追加。ターミナルを使わずに新しい画像を登録でき、進捗とわかりやすいエラーを表示します。
