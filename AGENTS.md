# eagle-embed

Semantic search for an Eagle library. Core in Python (`eagle_search/`), two adapters (`adapters/eagle-plugin`, `adapters/flow-launcher`). Architecture and interfaces: `docs/DESIGN.md`.

## Before you change something

Read the matching note in `docs/solutions/` first. For the Eagle plugin UI that is `docs/solutions/ui-bugs/eagle-plugin-glisse-overrides-and-chromium-108.md`. For anything that indexes, triggers a run or needs Eagle's local API, read `docs/solutions/integration-issues/index-triggers-eagle-api-and-overlapping-runs.md`; before restarting `serve` or the watcher through their tasks, `docs/solutions/workflow-issues/restarting-a-task-run-service-and-verifying-it.md`. After solving a problem that took more than one attempt, add a note there (the `ce-compound` skill does this).

## Checks

- Core: `uv run pytest -q` (no network, no Eagle needed).
- Eagle plugin: `pnpm test` in `adapters/eagle-plugin`. It builds, then runs the logic, i18n, build and style tests.
- Flow Launcher plugin: `go test` in `adapters/flow-launcher`.
- Run Python as `python`, never `python3`; this machine's `python3` can fail under mise.
- Index triggers are events (new image, logon, wake, the plugin button, `index` by hand), never a timer. Every caller of `index` goes through `eagle_search/lock.py`; a new trigger needs no new lock, but must treat "Eagle's API did not answer" as a normal outcome and say so in its status.
- `ops/chromium108-check/shots.js` (run with an Electron 22 binary, environment `SHOT_SET=...`) has a `SHOT_SET=index` set (the plugin button in each state; the preload mocks `/index` and `/index/status`) and `SHOT_LOCALE` to capture one locale at a time on a loaded machine.

## Eagle plugin rules

- Eagle 4.0 runs Electron 22.3.7 (Chromium 108). No `color-mix()`, no `oklch()`, and `background-clip: text` needs the `-webkit-` form. Dots Engine's DOM and SVG renderers emit `color-mix()` and `light-dark()`, so use its default canvas renderer. A headless Chromium screenshot will not show these failures. `test/style-rules.test.ts` guards the CSS.
- Glisse draws its own glass. Change only layout and `--lg-*` variables. Never override its background, border, shadow or blur, and never give `SegmentedControl` a width or class.
- Every user-facing string goes through `t()` and needs an entry in all four files in `src/locales/`. `test/translate.test.ts` enforces equal keys and placeholders.
- The window loads from `file://`: one classic deferred script, no module scripts, workers inline. `test/build.test.ts` guards this.
- After a layout or scroll change run `pwsh -NoProfile -File ops\chromium108-check\run.ps1`: it measures the built plugin in Electron 22.3.7, Eagle's own Chromium 108, with real wheel and focus input. A headless Chromium screenshot is not proof for Eagle.
- Apply a plugin change with `pwsh -NoProfile -File ops\install-eagle-plugin.ps1`, then restart Eagle. Eagle also remembers the window size in `window-state.json`; the plugin resets it on start.

## Safety

- API keys never go in `config.toml`, in code, in a response or in a log. They live in the environment or in `~/.config/mise/secrets.env`.
- `serve` listens on loopback only. The `/config` routes need the token in `~/.config/eagle-embed/serve.token` and a loopback `Host` header. Do not loosen either.
- Never commit `*.db`, `secrets.env`, `serve.token` or `window-state.json`.

## Releasing

- The repository is public. `pwsh -NoProfile -File ops\package-release.ps1` runs the tests, builds `release/` (the `.eagleplugin`, the Flow plugin zip, `SHA256SUMS.txt`) and fails if a package holds a secret, cache, `window-state.json` or `devTools: true`. Bump the version in `public/manifest.json` and `adapters/flow-launcher/plugin.json` together; the script refuses to build when they differ.
- Eagle's Plugin Center review reads `docs/store-listing.md` (limits are checked by hand against Eagle's criteria: name 30 characters, description 200 in English and 100 in Chinese or Japanese) and the covers in `docs/assets/store/`. Submission itself is manual, on Eagle's community site, with the `.eagleplugin` from `release/`.
- Dots Engine (`src/components/ui/`) is MIT with the Commons Clause: it ships free inside this plugin and must never be sold, alone or in a kit. `THIRD_PARTY_NOTICES.md` and `LICENSE` are copied into `dist/` by `vite.config.ts`; `test/build.test.ts` fails if they are missing.
- The personal organizer (`skills/eagle-organize/`, `assets/ai-action/`, `docs/MIGRATION.md`, `ops/eagle-organize-task.ps1`) stays on this disk and is ignored by git on purpose: it depends on a private account and a local gateway. Do not add it back. Its scheduled tasks and the `~/.agents/skills/eagle-organize` junction still point at those folders.
- Screenshots and covers come from `ops/chromium108-check/shots.js` with generated demo images, never from a real library.
