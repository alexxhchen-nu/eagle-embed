---
title: Eagle plugin UI broke when Glisse's glass was overridden and Chromium 108 was ignored
date: 2026-12-07
category: ui-bugs
module: adapters/eagle-plugin
problem_type: ui_bug
component: frontend
symptoms:
  - "SegmentedControl thumb sits off the selected tab"
  - "A line runs across the settings switch when it is pressed"
  - "Search text shows as a solid grey box"
  - "Selected card and settings borders look doubled or wrong in Eagle but fine in a normal browser"
  - "Window opens at an old size whatever manifest.json says"
  - "Settings dialog scrolls sideways and the first characters of the labels are clipped"
root_cause: config_error
resolution_type: code_fix
severity: medium
tags: [eagle-plugin, glisse, chromium-108, electron-22, css]
---

# Eagle plugin UI broke when Glisse's glass was overridden and Chromium 108 was ignored

## Problem
The plugin's UI looked right in headless Chromium and wrong in Eagle, repeatedly, and each fix added more CSS that caused the next problem. Two causes, both detectable from the source.

## Root cause
1. **Glisse's glass was restyled.** Glisse's own rule (its `styling.md`) says to change only layout and `--lg-*` variables. Overriding a switch's track and thumb made its pressed knob draw a line across the pill. Giving a `SegmentedControl` `style={{ width: 210 }}` while its two tabs totalled 168px moved the thumb 21px off the selected tab, because Glisse positions the thumb from the tab width, not the container width.
2. **Eagle 4.0 is Electron 22.3.7, Chromium 108.** It parses no `color-mix()` or `oklch()` and only the `-webkit-` form of `background-clip: text`. An unparsable rule is dropped silently, so the element falls back to a default. beUI's `TextShimmer` rendered as a grey box for that reason, and my `color-mix()` borders and tints never applied. The version is not shown in Eagle's UI: `C:\Program Files\Eagle\version` holds `22.3.7` and Electron 22 ships Chromium 108.

## Solution
- Removed every override of Glisse's background, border, shadow and blur. Own look comes from our own elements (`OutlineSwitch`, plain buttons) and `outline`, never from restyling `.lg-*`.
- Dropped the fixed width on `SegmentedControl`.
- Converted every `oklch()` and `color-mix()` in our own stylesheets (`adapters/eagle-plugin/src/index.css` and `adapters/eagle-plugin/src/theme.css`) to static `rgba()` or hex, set the build target to `chrome108`, and added `-webkit-background-clip: text` for the shimmer.
- Guard: `adapters/eagle-plugin/test/style-rules.test.ts` fails on a Glisse glass override, on any `color-mix()` or `oklch()` in our CSS, and on a styled `SegmentedControl`. Run by `pnpm test`.

## What the test cannot hold
- **Headless Chromium cannot show these.** It is far newer than Chromium 108, so it renders the broken CSS correctly. Judge Eagle-specific rendering by the version above, not by a headless screenshot.
- **Eagle remembers window size.** `window-state.json` in the plugin folder overrides `manifest.json` `width` and `height`. The plugin calls `eagle.window.setSize(920, 620)` on start to open at the designed size.
- **Scroll flicker in the settings dialog** came from the "refraction off while scrolling" hook toggling `data-glisse-refraction` under an open dialog. It now ignores scrolls while a `dialog` is open.
- **Glisse refraction is the main scroll cost.** In headless Chromium the grid scrolled at a 5.6 ms median either way, so the cost only shows on the real GPU. The settings switch "Glass bending" turns refraction off.

## Settings dialog scrolled sideways (fixed twice before it held)
Glisse's `SegmentedControl` keeps a hidden label layer (`.lg-tab-labels`) wider than the control, so it overhangs the right edge of whatever contains it. In the settings scroll box that widened the box (`scrollWidth` 572 over `clientWidth` 560), which showed a sideways bar and pushed the content left. Two earlier "fixes" did not hold:
- `overflow-x: hidden` only hid the bar. The box was still wider than itself (564 over 560) and I reported it fixed from a headless screenshot.
- A second `.settings-stack { padding }` rule, added later at the same specificity, silently overrode the first, so the intended gutter never applied.
It holds with one `padding: 0 16px` rule on `.settings-stack` (the gutter the label layer needs) plus `overflow-x: hidden` as the safety net. `adapters/eagle-plugin/test/style-rules.test.ts` fails on a second padding rule, on a gutter under 16px, and on a missing `overflow-x: hidden`.

**Measure layout in Eagle's own engine, not a headless browser.** `ops/chromium108-check/run.ps1` loads the built plugin in Electron 22.3.7 (the same Chromium 108), opens settings in file and plugin mode at four sizes, sends real sideways and shift wheel input, focuses every control, and fails when `scrollWidth` exceeds `clientWidth`, anything sits outside the box, or the box moves sideways. With the old 4px padding it fails (562 over 550, exit 1); with 16px it passes. Pitfalls found building it: Electron's stdout is not a pipe on Windows, so the result comes back through the `C108_RESULT` file; and without `CalculateNativeWinOcclusion` disabled the window counts as covered and every capture is empty.

**The real Eagle window cannot be driven in the background.** Eagle's Chromium drops background clicks and keys, and the toolbar's plugin button is not in the accessibility tree, so opening the plugin needs the user's keyboard and mouse (takeover) or a manual click.

## Known gap: vendored Dots Engine code
`adapters/eagle-plugin/src/components/ui/dot-matrix/dot-matrix-look.ts` still builds `color-mix()` and `light-dark()` strings. Only the DOM and SVG renderers and the server-render frame use them. The plugin uses the default canvas renderer, which paints from JavaScript. Its `darkAt` in `dot-matrix-theme.ts` falls back to `matchMedia("(prefers-color-scheme: dark)")` when `light-dark()` is unsupported, so the dots follow the system theme, not Eagle's own theme. Not verified in Eagle. `adapters/eagle-plugin/test/style-rules.test.ts` fails if any component outside that folder passes a `renderer` prop, which is how this path would be reached.

## Prevention
Run `pnpm test` in `adapters/eagle-plugin` before building, then `pwsh -NoProfile -File ops\chromium108-check\run.ps1` for any layout or scroll change. When a UI bug appears in Eagle but not in a browser, check Chromium 108 syntax support first. Do not say a layout is fixed from a headless screenshot, and when two rules set the same property on one selector, merge them.
