// Regression: Eagle loads the plugin from file://, where module scripts and `crossorigin` requests do not load
// (an earlier build produced a blank window). The built page must be one classic deferred script plus a plain stylesheet,
// every asset it references must exist and be a relative path, and Eagle's manifest must sit next to it.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const dist = path.join(import.meta.dirname, "..", "dist");
const html = fs.readFileSync(path.join(dist, "index.html"), "utf8");

test("index.html uses classic scripts and no crossorigin attribute", () => {
    assert.doesNotMatch(html, /type="module"/);
    assert.doesNotMatch(html, /crossorigin/);
    assert.match(html, /<script defer src="\.\/assets\/[^"]+\.js"><\/script>/);
});

test("every referenced asset is a relative path to a file that exists", () => {
    const refs = [...html.matchAll(/(?:src|href)="([^"]+)"/g)].map((m) => m[1]);
    assert.ok(refs.length >= 2, "expected a script and a stylesheet");
    for (const ref of refs) {
        assert.match(ref, /^\.\//, ref);
        assert.ok(fs.existsSync(path.join(dist, ref)), ref);
    }
});

test("the bundle is one self-contained script (no import/export or dynamic chunks)", () => {
    const js = [...html.matchAll(/<script defer src="\.\/([^"]+)"/g)].map((m) => m[1]);
    assert.equal(js.length, 1);
    const code = fs.readFileSync(path.join(dist, js[0]), "utf8");
    assert.doesNotMatch(code, /^\s*(import|export)\s/m);
});

test("manifest.json and the logo are in the plugin folder and the manifest points at index.html", () => {
    const manifest = JSON.parse(fs.readFileSync(path.join(dist, "manifest.json"), "utf8"));
    assert.equal(manifest.main.url, "index.html");
    assert.ok(fs.existsSync(path.join(dist, "logo.png")));
});

test("Eagle's _locales folder ships every language and the manifest names them", () => {
    const manifest = JSON.parse(fs.readFileSync(path.join(dist, "manifest.json"), "utf8"));
    assert.equal(manifest.name, "{{manifest.app.name}}");
    for (const l of manifest.languages) {
        const d = JSON.parse(fs.readFileSync(path.join(dist, "_locales", l + ".json"), "utf8"));
        assert.ok(d.manifest.app.name, l);
    }
    assert.ok(manifest.languages.includes(manifest.fallbackLanguage));
});

test("the release manifest has developer tools off (Eagle's review rejects devTools: true)", () => {
    const manifest = JSON.parse(fs.readFileSync(path.join(dist, "manifest.json"), "utf8"));
    assert.notEqual(manifest.devTools, true);
    assert.ok(manifest.id && manifest.name);
});

test("the plugin folder carries the license and the third-party notices (Dots Engine's Commons Clause and the font license must travel with the code)", () => {
    assert.match(fs.readFileSync(path.join(dist, "LICENSE"), "utf8"), /MIT License/);
    const notices = fs.readFileSync(path.join(dist, "THIRD_PARTY_NOTICES.md"), "utf8");
    for (const needle of ["Commons Clause", "Dots Engine", "beUI", "Kubai", "SIL OPEN FONT LICENSE"]) assert.match(notices, new RegExp(needle, "i"), needle);
});
