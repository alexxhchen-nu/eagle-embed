// Two rules this plugin broke before and paid for in screenshots. Both are cheap to detect in the source.
//
// 1. Glisse draws its own glass (background, border, shadow, blur). Overriding that, or giving a Glisse control a width it did not
//    measure itself, breaks its geometry: a fixed width on SegmentedControl pushed the thumb 21px off the selected tab, and a
//    restyled switch drew a line through itself when pressed. Glisse's own rule: only layout and --lg-* variables.
// 2. Eagle 4.0 runs Electron 22 (Chromium 108). It cannot parse color-mix() or oklch(). The rule is dropped silently and the element
//    falls back to the default, which looks like a random design bug, not a syntax problem.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.join(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

/** Rules of a stylesheet as {selector, body}; flattens @media and @supports blocks, drops comments. */
export function rules(css: string): Array<{ selector: string; body: string }> {
    const clean = css.replace(/\/\*[\s\S]*?\*\//g, "");
    const out: Array<{ selector: string; body: string }> = [];
    const re = /([^{}]+)\{([^{}]*)\}/g;
    for (let m = re.exec(clean); m; m = re.exec(clean)) {
        const selector = m[1].trim().replace(/^@[^{]*\{\s*/, "");
        if (selector && !selector.startsWith("@")) out.push({ selector, body: m[2] });
    }
    return out;
}

const MATERIAL = /^\s*(background(-[a-z]+)?|border(-[a-z-]+)?|box-shadow|(-webkit-)?backdrop-filter|filter)\s*:/;

/** Declarations that restyle Glisse's glass. Scrollbar pseudo-elements are not glass, and --lg-* variables are the sanctioned way. */
export function glassOverrides(css: string): string[] {
    const bad: string[] = [];
    for (const { selector, body } of rules(css)) {
        if (!/\.lg-/.test(selector) || /::-webkit-scrollbar/.test(selector)) continue;
        for (const decl of body.split(";")) {
            if (MATERIAL.test(decl)) bad.push(`${selector} { ${decl.trim()} }`);
        }
    }
    return bad;
}

export function chromium108Hazards(css: string): string[] {
    return [...css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/\b(color-mix|oklch|oklab|lch|lab)\(/g)].map((m) => m[0]);
}

/** A Glisse SegmentedControl must size itself: a width on it breaks the thumb's position. */
export function sizedSegmented(tsx: string): boolean {
    return /<SegmentedControl\b[^>]*\b(style|className)=/s.test(tsx);
}

const sources = ["src/index.css", "src/theme.css"];
const components = fs.readdirSync(path.join(root, "src/components")).filter((f) => f.endsWith(".tsx")).map((f) => "src/components/" + f).concat("src/App.tsx");

test("our CSS never restyles Glisse's glass (only layout and --lg-* variables)", () => {
    for (const file of sources) assert.deepEqual(glassOverrides(read(file)), [], `${file}: use a --lg-* variable or your own element instead`);
});

test("our CSS holds no syntax Eagle's Chromium 108 cannot parse", () => {
    for (const file of sources) assert.deepEqual(chromium108Hazards(read(file)), [], `${file}: use a static colour (rgba or hex)`);
});

test("no Glisse SegmentedControl is given its own style or class", () => {
    for (const file of components) assert.equal(sizedSegmented(read(file)), false, `${file}: let SegmentedControl size itself`);
});

test("no component picks a Dots Engine renderer (the DOM and SVG ones emit color-mix and light-dark, which Chromium 108 drops)", () => {
    for (const file of components) assert.doesNotMatch(read(file), /\brenderer=|dot-matrix-(dom|svg|webgl)/, `${file}: use the default canvas renderer`);
});

test("the settings scroll box never scrolls sideways, and its gutter is defined once", () => {
    const css = read("src/index.css");
    const box = rules(css).filter((r) => r.selector === ".settings-scroll");
    assert.ok(box.some((r) => /overflow-x\s*:\s*hidden/.test(r.body)), ".settings-scroll needs overflow-x: hidden");
    // Glisse's SegmentedControl has a hidden label layer wider than itself. The side padding keeps it inside the box; a second
    // .settings-stack padding rule once silently overrode the first and the box scrolled sideways again.
    const stack = rules(css).filter((r) => r.selector === ".settings-stack" && /(^|;)\s*padding\s*:/.test(r.body));
    assert.equal(stack.length, 1, ".settings-stack must set padding in exactly one rule");
    assert.match(stack[0].body, /padding\s*:\s*0\s+(1[6-9]|[2-9]\d)px/, "keep at least 16px side padding so the segmented control's label layer fits");
});

test("the detectors catch what they exist for", () => {
    assert.deepEqual(glassOverrides(".lg-switch-thumb { box-shadow: none; }"), [".lg-switch-thumb { box-shadow: none }"]);
    assert.equal(glassOverrides("dialog.lg-modal .lg-input { background: red !important; }").length, 1);
    assert.equal(glassOverrides("@media (min-width: 1px) { .lg-card { border: 1px solid red; } }").length, 1);
    assert.deepEqual(glassOverrides(".lg-scroller::-webkit-scrollbar-thumb { background: red; }"), []);
    assert.deepEqual(glassOverrides(".lg-input { max-width: none; outline: 1px solid red; --lg-fill: red; }"), []);
    assert.deepEqual(glassOverrides(".mine { background: red; }"), []);
    assert.deepEqual(chromium108Hazards("a{color:color-mix(in oklab, red 50%, blue);b:oklch(70% 0.1 20)}"), ["color-mix(", "oklch("]);
    assert.deepEqual(chromium108Hazards("a{color:#fff;background:rgba(0,0,0,.5)} /* never color-mix() here */"), []);
    assert.equal(sizedSegmented('<SegmentedControl items={a} style={{ width: 210 }} />'), true);
    assert.equal(sizedSegmented('<SegmentedControl\n size="sm"\n items={a}\n/>'), false);
});
