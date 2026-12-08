import test from "node:test";
import assert from "node:assert/strict";
import type { IndexStatus } from "../src/lib/api.ts";
import { indexNotice } from "../src/lib/indexNotice.ts";
import { setLocale } from "../src/lib/translate.ts";

const base: IndexStatus = { state: "running", total: 120, todo: 40, embedded: 12, failed: 0, removed: 0, reason: null, error: null, finished_at: null };
const notice = (s: Partial<IndexStatus> | null, problem = null as Parameters<typeof indexNotice>[1], starting = false) =>
    indexNotice(s ? { ...base, ...s } : null, problem, starting, "http://h");

setLocale("en");

test("a run shows its progress, and 'Reading library' while nothing is counted yet", () => {
    const n = notice({})!;
    assert.deepEqual([n.tone, n.text, n.progress], ["run", "Embedding 12 / 40", 0.3]);
    assert.equal(n.speak, "Indexing started", "a screen reader is not interrupted at every poll");
    assert.equal(notice({ todo: 0, embedded: 0 })!.text, "Reading library…");
    assert.equal(notice({ todo: 0, embedded: 0 })!.progress, null);
    assert.equal(notice(null, null, true)!.text, "Reading library…");
    assert.equal(notice({ embedded: 99 })!.progress, 1, "the bar never overflows");
});

test("a finished run says how many were added, or that nothing was new, and mentions unreadable ones", () => {
    assert.equal(notice({ state: "done", embedded: 7 })!.text, "Added 7 new images");
    assert.equal(notice({ state: "done", embedded: 1 })!.text, "Added 1 new image");
    const none = notice({ state: "done", embedded: 0 })!;
    assert.deepEqual([none.tone, none.text, none.detail], ["ok", "Nothing new", undefined]);
    const some = notice({ state: "done", embedded: 7, failed: 3 })!;
    assert.deepEqual([some.tone, some.detail], ["warn", "3 could not be read"]);
    assert.match(some.speak, /Added 7 new images\. 3 could not be read/);
});

test("a failed run is explained by its reason", () => {
    assert.equal(notice({ state: "failed", reason: "eagle", error: "x" })!.text, "Eagle is not answering. Restart Eagle and try again.");
    assert.equal(notice({ state: "failed", reason: "embedder", error: "x" })!.text, "The embedding provider refused the request. Check the model settings.");
    const other = notice({ state: "failed", reason: "other", error: "disk full" })!;
    assert.equal(other.tone, "bad");
    assert.equal(other.detail, "disk full");
});

test("a refused start is explained, and idle shows nothing", () => {
    assert.equal(notice(null, { kind: "busy" })!.text, "Another index run is going. Try again in a moment.");
    assert.match(notice(null, { kind: "auth" })!.text, /access token is missing or wrong/);
    assert.match(notice(null, { kind: "unreachable" })!.text, /http:\/\/h/);
    assert.equal(notice(null, { kind: "other", message: "boom" })!.text, "boom");
    assert.equal(notice({ state: "idle" }), null);
    assert.equal(notice(null), null);
});
