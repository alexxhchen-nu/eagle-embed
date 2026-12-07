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

## Known gap: vendored Dots Engine code
`adapters/eagle-plugin/src/components/ui/dot-matrix/dot-matrix-look.ts` still builds `color-mix()` and `light-dark()` strings. Only the DOM and SVG renderers and the server-render frame use them. The plugin uses the default canvas renderer, which paints from JavaScript. Its `darkAt` in `dot-matrix-theme.ts` falls back to `matchMedia("(prefers-color-scheme: dark)")` when `light-dark()` is unsupported, so the dots follow the system theme, not Eagle's own theme. Not verified in Eagle. `adapters/eagle-plugin/test/style-rules.test.ts` fails if any component outside that folder passes a `renderer` prop, which is how this path would be reached.

## Prevention
Run `pnpm test` in `adapters/eagle-plugin` before building. When a UI bug appears in Eagle but not in a browser, check Chromium 108 syntax support first.
