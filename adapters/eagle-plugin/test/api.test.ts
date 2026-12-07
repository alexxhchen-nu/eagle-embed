// Run: pnpm test (from adapters/eagle-plugin)
import test from "node:test";
import assert from "node:assert/strict";
import * as API from "../src/lib/api.ts";

const reply = (status: number, body?: unknown) => () =>
    Promise.resolve({ status, json: () => (body === undefined ? Promise.reject(new Error("not json")) : Promise.resolve(body)) });

test("normalizeBase accepts loopback addresses and keeps only the origin", () => {
    assert.equal(API.normalizeBase("http://127.0.0.1:8737"), "http://127.0.0.1:8737");
    assert.equal(API.normalizeBase("  http://localhost:9000/some/path?x=1 "), "http://localhost:9000");
    assert.equal(API.normalizeBase("http://[::1]:8737"), "http://[::1]:8737");
});

test("normalizeBase refuses anything that could send queries off this computer", () => {
    for (const bad of ["http://example.com", "http://192.168.1.5:8737", "http://0.0.0.0:8737", "ftp://127.0.0.1", "file:///c:/x", "127.0.0.1:8737", "", null, undefined, "not a url"]) {
        assert.equal(API.normalizeBase(bad), null, String(bad));
    }
});

test("urls encode user text, including Chinese and reserved characters", () => {
    assert.equal(API.searchUrl("http://h", "复古 海报&k=1", 5), "http://h/search?q=%E5%A4%8D%E5%8F%A4%20%E6%B5%B7%E6%8A%A5%26k%3D1&k=5");
    assert.equal(API.likeUrl("http://h", "A/B C"), "http://h/like?id=A%2FB%20C&k=24");
    assert.equal(API.healthUrl("http://h"), "http://h/health");
});

test("call returns the body on success", async () => {
    const r = await API.call<{ results: { id: string }[] }>(reply(200, { results: [{ id: "a", name: "n", score: 0.5 }] }), "u");
    assert.equal(r.ok, true);
    assert.equal(r.body!.results[0].id, "a");
});

test("call explains each documented error status", async () => {
    const cases: Array<[number, unknown, RegExp]> = [
        [400, { error: "missing parameter 'q'" }, /missing parameter/],
        [404, { error: "no item matches 'x'" }, /no item matches/],
        [409, { error: "27 items match 'poster'", matches: [] }, /27 items match/],
        [502, { error: "upstream down" }, /embedding service failed: upstream down/],
        [503, { error: "no vectors for gemini-embedding-2 @ 1536; the store holds nothing" }, /no vectors for/],
        [500, { error: "boom" }, /HTTP 500/],
    ];
    for (const [status, body, pattern] of cases) {
        const r = await API.call(reply(status, body), "u");
        assert.equal(r.ok, false, String(status));
        assert.equal(r.status, status);
        assert.match(r.message, pattern);
    }
});

test("call never throws: unreachable service, synchronous throw, non-JSON reply", async () => {
    const down = await API.call(() => Promise.reject(new TypeError("Failed to fetch")), "u");
    assert.deepEqual([down.ok, down.status, down.message], [false, 0, "unreachable"]);
    const thrown = await API.call(() => { throw new Error("sync"); }, "u");
    assert.equal(thrown.message, "unreachable");
    const html = await API.call(reply(200, undefined), "u");
    assert.equal(html.ok, false);
    assert.match(html.message, /not JSON/);
});

test("explain tells the user how to start the service when it is unreachable", () => {
    const msg = API.explain({ ok: false, status: 0, body: null, message: "unreachable" }, "http://127.0.0.1:8737");
    assert.match(msg, /not running at http:\/\/127\.0\.0\.1:8737/);
    assert.match(msg, /eagle_embed\.py serve/);
    assert.equal(API.explain({ ok: false, status: 400, body: null, message: "bad" }, "x"), "bad");
});

test("joinHits keeps the service's order, drops items Eagle no longer has, prefers Eagle's current name", () => {
    const hits = [
        { id: "c", name: "old-c", score: 0.9 },
        { id: "gone", name: "gone", score: 0.8 },
        { id: "a", name: "old-a", score: 0.7 },
    ];
    const items: Array<API.EagleItem | null> = [
        { id: "a", name: "new-a", thumbnailURL: "file:///a.png" },
        null,
        { id: "c", name: "", thumbnailURL: "file:///c.png" },
    ];
    assert.deepEqual(API.joinHits(hits, items as API.EagleItem[]), [
        { id: "c", name: "old-c", score: 0.9, thumbnailURL: "file:///c.png" },
        { id: "a", name: "new-a", score: 0.7, thumbnailURL: "file:///a.png" },
    ]);
    assert.deepEqual(API.joinHits(undefined, undefined), []);
});

test("percent rounds and clamps", () => {
    assert.equal(API.percent(0.6289), "63%");
    assert.equal(API.percent(1.2), "100%");
    assert.equal(API.percent(-0.3), "0%");
});

test("debounce runs once with the last arguments, and cancel stops it", () => {
    const pending: Array<(() => void) | null> = [];
    const timers = {
        setTimeout: (fn: () => void) => { pending.push(fn); return pending.length; },
        clearTimeout: (id: unknown) => { pending[(id as number) - 1] = null; },
    };
    const seen: string[] = [];
    const d = API.debounce((x: string) => { seen.push(x); }, 100, timers);
    d("a"); d("b"); d("c");
    pending.forEach((f) => f?.());
    assert.deepEqual(seen, ["c"]);
    pending.length = 0; // a fresh timer list for the second half
    d("x"); d.cancel();
    pending.forEach((f) => f?.());
    assert.deepEqual(seen, ["c"]);
});

/* ---- /config routes ---- */

const EMBED: API.EmbedSettings = { provider: "jina", model: "jina-clip-v2", dim: 512, base_url: "https://api.jina.ai/v1", api_key_env: "JINA_API_KEY" };

function recorder(status: number, body: unknown) {
    const calls: Array<{ url: string; init?: API.RequestOptions }> = [];
    const fetchFn: API.FetchFn = (url, init) => {
        calls.push({ url, init });
        return Promise.resolve({ status, json: () => Promise.resolve(body) });
    };
    return { fetchFn, calls };
}

test("every /config request carries the token header, and only POST/PUT bodies are JSON", async () => {
    const { fetchFn, calls } = recorder(200, {});
    await API.getConfig(fetchFn, "http://h", "tok");
    await API.reloadConfig(fetchFn, "http://h", "tok");
    await API.testConfig(fetchFn, "http://h", "tok", EMBED, "k");
    await API.saveConfig(fetchFn, "http://h", "tok", EMBED, "");
    assert.deepEqual(calls.map((c) => [c.init?.method, c.url]), [
        ["GET", "http://h/config"],
        ["POST", "http://h/config/reload"],
        ["POST", "http://h/config/test"],
        ["PUT", "http://h/config"],
    ]);
    for (const c of calls) assert.equal(c.init?.headers?.["X-Embed-Token"], "tok");
    assert.equal(calls[0].init?.body, undefined);
    assert.equal(calls[1].init?.body, undefined);
    assert.equal(calls[0].init?.headers?.["Content-Type"], undefined);
    assert.equal(calls[2].init?.headers?.["Content-Type"], "application/json");
    assert.deepEqual(JSON.parse(calls[2].init!.body!), { embed: EMBED, api_key: "k" });
});

test("the key is sent only when one was typed, and never inside `embed`", () => {
    assert.deepEqual(API.configBody(EMBED, ""), { embed: EMBED });
    const withKey = API.configBody(EMBED, "sk-secret");
    assert.equal(withKey.api_key, "sk-secret");
    assert.doesNotMatch(JSON.stringify(withKey.embed), /sk-secret/);
});

test("a missing token sends no header; a pasted token loses whitespace and non-ASCII so fetch cannot throw on it", () => {
    assert.deepEqual(API.jsonRequest("GET", "").headers, {});
    assert.equal(API.jsonRequest("GET", " ab12\r\n cd34\n").headers?.["X-Embed-Token"], "ab12cd34");
    assert.equal(API.cleanToken("令牌abc"), "abc");
    assert.equal(API.cleanToken(null), "");
});

test("the request methods are never put on the read-only routes", async () => {
    const { fetchFn, calls } = recorder(200, { results: [] });
    await API.call(fetchFn, API.healthUrl("http://h"));
    assert.equal(calls[0].init, undefined);
});

test("config failures: 401, 403, 409, 400 and 413 each give a message the user can act on", async () => {
    const cases: Array<[number, unknown, RegExp]> = [
        [401, { error: "invalid token" }, /access token is missing or wrong/],
        [403, { error: "Host not allowed" }, /Host not allowed/],
        [409, { error: "model is set by EAGLE_EMBED_MODEL" }, /EAGLE_EMBED_MODEL/],
        [400, { error: "dim 9999 is outside 128..3072" }, /outside 128\.\.3072/],
        [413, { error: "body too large" }, /too large/],
    ];
    for (const [status, body, pattern] of cases) {
        const r = await API.saveConfig(recorder(status, body).fetchFn, "http://h", "t", EMBED, "");
        assert.equal(r.ok, false, String(status));
        assert.equal(r.status, status);
        assert.match(r.message, pattern);
    }
});

test("a successful save returns the reply, including reindex_needed", async () => {
    const r = await API.saveConfig(recorder(200, { embed: EMBED, reindex_needed: true }).fetchFn, "http://h", "t", EMBED, "");
    assert.equal(r.ok, true);
    assert.equal(r.body?.reindex_needed, true);
});

test("an unreachable service is reported as such on /config too", async () => {
    const r = await API.getConfig(() => Promise.reject(new TypeError("Failed to fetch")), "http://h", "t");
    assert.deepEqual([r.ok, r.status, r.message], [false, 0, "unreachable"]);
});
