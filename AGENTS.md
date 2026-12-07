# eagle-embed

Semantic search for an Eagle library. Core in Python (`eagle_search/`), two adapters (`adapters/eagle-plugin`, `adapters/flow-launcher`). Architecture and interfaces: `docs/DESIGN.md`.

## Before you change something

Read the matching note in `docs/solutions/` first. For the Eagle plugin UI that is `docs/solutions/ui-bugs/eagle-plugin-glisse-overrides-and-chromium-108.md`. After solving a problem that took more than one attempt, add a note there (the `ce-compound` skill does this).

## Checks

- Core: `uv run pytest -q` (no network, no Eagle needed).
- Eagle plugin: `pnpm test` in `adapters/eagle-plugin`. It builds, then runs the logic, i18n, build and style tests.
- Flow Launcher plugin: `go test` in `adapters/flow-launcher`.
- Run Python as `python`, never `python3`; this machine's `python3` can fail under mise.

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
