# Submitting Embed Search to the Eagle Plugin Center (v0.1.2)

Everything the submission needs, in the order you use it. The copy for every form field is in `docs/store-listing.md`; this page is the procedure and the evidence.

## 1. Files to upload

| What | File | Check |
|---|---|---|
| Plugin package | `release/eagle-embed-search-0.1.2.eagleplugin` (about 357 KB) | SHA-256 matches `release/SHA256SUMS.txt`; downloaded from the published GitHub release v0.1.2 |
| Icon | inside the package: `logo.png`, 320 x 320, white dot-matrix magnifier on a black rounded square, transparent corners | filled artwork with rounded corners; no stretching |
| Covers, one per locale | `docs/assets/store/cover-en.png`, `cover-zh_CN.png`, `cover-zh_TW.png`, `cover-ja_JP.png` (1614 x 1089 each) | real plugin window in Eagle's own Chromium 108, query written in that locale |

`release/` also holds the Flow Launcher zip. Do not upload that one to Eagle.

## 2. Form fields

Open `docs/store-listing.md` and paste, per locale (en, zh_CN, zh_TW, ja_JP): Name, Short description, Introduction, Changelog. Support contact: `https://github.com/alexxhchen-nu/eagle-embed/issues`.

Measured against Eagle's Store Listing Copy rules:

| Locale | Name (max 30, 6 words) | Short description (max 200 en, 100 zh/ja) |
|---|---|---|
| en | Embed Search: 12, 2 words | 126 |
| zh_CN | 向量搜图: 4 | 50 |
| zh_TW | 向量搜圖: 4 | 50 |
| ja_JP | ベクトル検索: 6 | 53 |

Every listing says what is needed before use (the companion service, an embedding API key, one indexing run), what is sent where (thumbnails, the search text), what the plugin reads and writes, and the two limits that decide whether it works at all (Windows only, Eagle 4.0 or newer). Jina is stated as implemented but not run against the live API.

## 3. Review notes and test key

Eagle asks for reproducible steps when a plugin needs an API key or an external service. Paste the section "Notes for the reviewer" from `docs/store-listing.md` into the submission notes.

Make the key for the reviewer:

1. Google AI Studio or Google Cloud console: create a new API key in a project used for nothing else.
2. Restrict it to the Generative Language API (Credentials > the key > API restrictions). A key cannot be limited to embeddings only; the restriction above is the narrowest Google offers.
3. Put a small budget alert on the project. Reviewing 20 images costs well under one cent.
4. Paste the key in the submission page's test-credentials field, never in the package or in this repository.
5. After the review result arrives, delete the key.

## 4. Submit

In Eagle: Submit (top right) > Submit Plugin > Upload > choose the `.eagleplugin` > fill the fields for each locale > paste the review notes and test key > Submit for review.

Submitting publishes under your account and accepts Eagle's developer terms, so it is yours to click.

## 5. What was verified, and what was not

Verified on 2026-12-08:

- The package opens, holds 13 files, has `manifest.json` at the root with `id`, `name`, version 0.1.2 and `devTools: false`.
- No `.env`, keys, caches, logs, version-control folders, nested archives or binaries in the package. Third-party licences ship as `THIRD_PARTY_NOTICES.md` and `LICENSE`.
- The packaged script contains the new `/index/status` call, so it is the build with the button.
- Name and description lengths (table above).
- The release build runs in Eagle's own Chromium 108; screenshots of the button in running, done and failed states were checked in dark and light, down to the minimum 520 px width.
- Service routes `POST /index` and `GET /index/status` on a live service against a live Eagle: 401 without the token, 202 on start, 409 on a second start, `done` at the end; a test image added to Eagle was found, tagged and embedded by the watcher.

Not verified:

- Clicking the real button inside the installed plugin in Eagle. The interface was checked against a mocked service, the service against a real Eagle, but not the two together.
- The `.eagleplugin` is built by `ops/package-release.ps1` (a zip of the plugin folder with the manifest at the root, which is what Eagle's "Pack Plugin" writes), not exported by Eagle itself. Eagle's guide says to package with Eagle. If a reviewer objects, open the plugin in Eagle's plugin developer tools and export it there; the content is the same.
- Jina against the live Jina API. The listing says so.
- The wake-from-sleep indexing trigger (a personal setup, not part of the package).

## 6. After the result

- **Approved:** update the README's "not yet in the Plugin Center" lines (README.md, README.en.md, release notes) and add the Plugin Center link.
- **Changes requested:** the result page names the reason; fix it, rebuild from a clean release directory (`pwsh -NoProfile -File ops\package-release.ps1`), bump the version in both plugin manifests together, resubmit with a changelog that describes the real change.
