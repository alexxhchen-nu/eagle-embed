// Regression: Eagle plugin windows define Node's `module`, so api.js must ALSO publish window.SearchApi.
// Before the fix it only set module.exports there, plugin.js saw `undefined`, and the window stayed blank.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import path from "node:path";
import { fileURLToPath } from "node:url";

const src = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "../js/api.js"), "utf8");

test("in a window that has both `module` and `window`, SearchApi is a global and an export", () => {
    const win = {};
    const mod = { exports: {} };
    vm.runInNewContext(src, { window: win, module: mod, URL, encodeURIComponent, Promise, setTimeout, clearTimeout });
    assert.equal(typeof win.SearchApi?.searchUrl, "function");
    assert.equal(mod.exports, win.SearchApi);
});

test("in a plain browser window (no module), SearchApi is a global", () => {
    const win = {};
    vm.runInNewContext(src, { window: win, URL, encodeURIComponent, Promise, setTimeout, clearTimeout });
    assert.equal(typeof win.SearchApi?.normalizeBase, "function");
});

test("under node (no window), it is only an export", () => {
    const mod = { exports: {} };
    vm.runInNewContext(src, { module: mod, URL, encodeURIComponent, Promise, setTimeout, clearTimeout });
    assert.equal(typeof mod.exports.joinHits, "function");
});
