/* Pure logic of the Semantic Search plugin: URLs, reply handling, ordering. No DOM, no `eagle` global,
 * so it runs unchanged under `node --test`. Loaded as a classic script (module scripts do not load from file://).
 * The contract it speaks is docs/DESIGN.md section 4 (the `serve` interface).
 * Eagle plugin windows have Node's `module` defined, so the browser global is always set as well as module.exports. */
(function (root, factory) {
    var api = factory();
    if (typeof module === "object" && module.exports) module.exports = api;
    if (root) root.SearchApi = api;
})(typeof window !== "undefined" ? window : null, function () {
    "use strict";

    var DEFAULT_BASE = "http://127.0.0.1:8737";
    var LOOPBACK = ["127.0.0.1", "localhost", "[::1]", "::1"];

    /** A usable service address, or null. Only loopback http(s) is accepted: queries must never leave this PC. */
    function normalizeBase(raw) {
        var u;
        try {
            u = new URL(String(raw || "").trim());
        } catch (e) {
            return null;
        }
        if (u.protocol !== "http:" && u.protocol !== "https:") return null;
        if (LOOPBACK.indexOf(u.hostname) === -1) return null;
        return u.origin;
    }

    function searchUrl(base, q, k) {
        return base + "/search?q=" + encodeURIComponent(q) + "&k=" + (k || 24);
    }

    function likeUrl(base, id, k) {
        return base + "/like?id=" + encodeURIComponent(id) + "&k=" + (k || 24);
    }

    function healthUrl(base) {
        return base + "/health";
    }

    /** Calls `fetchFn(url)` and turns every outcome into {ok, status, body, message}. Never throws. */
    function call(fetchFn, url) {
        return Promise.resolve()
            .then(function () {
                return fetchFn(url);
            })
            .then(
                function (res) {
                    return res.json().then(
                        function (body) {
                            return describe(res.status, body);
                        },
                        function () {
                            return { ok: false, status: res.status, body: null, message: "The service sent a reply that is not JSON." };
                        }
                    );
                },
                function () {
                    return { ok: false, status: 0, body: null, message: "unreachable" };
                }
            );
    }

    function describe(status, body) {
        if (status >= 200 && status < 300) return { ok: true, status: status, body: body, message: "" };
        var detail = body && body.error ? String(body.error) : "";
        var message;
        if (status === 400) message = detail || "The request was not valid.";
        else if (status === 404) message = detail || "Not found.";
        else if (status === 409) message = detail || "Several items match.";
        else if (status === 502) message = "The embedding service failed: " + detail;
        else if (status === 503) message = detail || "Nothing is indexed yet. Run `eagle_embed.py index`.";
        else message = "Unexpected reply (HTTP " + status + "). " + detail;
        return { ok: false, status: status, body: body, message: message };
    }

    /** Explains a failed call to the user. `unreachable` means the service is not running. */
    function explain(outcome, base) {
        if (outcome.message === "unreachable") {
            return "The search service is not running at " + base + ". Start it with: uv run --script eagle_embed.py serve";
        }
        return outcome.message;
    }

    /** Hits from a serve reply joined with the Eagle items, in the service's order; hits Eagle no longer has are dropped. */
    function joinHits(hits, items) {
        var byId = {};
        (items || []).forEach(function (it) {
            if (it && it.id) byId[it.id] = it;
        });
        var out = [];
        (hits || []).forEach(function (h) {
            var it = byId[h.id];
            if (it) out.push({ id: h.id, name: it.name || h.name, score: h.score, thumbnailURL: it.thumbnailURL });
        });
        return out;
    }

    function percent(score) {
        return Math.round(Math.max(0, Math.min(1, score)) * 100) + "%";
    }

    function debounce(fn, ms, timers) {
        var t = null;
        var set = (timers && timers.setTimeout) || setTimeout;
        var clear = (timers && timers.clearTimeout) || clearTimeout;
        function wrapped() {
            var args = arguments;
            if (t !== null) clear(t);
            t = set(function () {
                t = null;
                fn.apply(null, args);
            }, ms);
        }
        wrapped.cancel = function () {
            if (t !== null) clear(t);
            t = null;
        };
        return wrapped;
    }

    return {
        DEFAULT_BASE: DEFAULT_BASE,
        normalizeBase: normalizeBase,
        searchUrl: searchUrl,
        likeUrl: likeUrl,
        healthUrl: healthUrl,
        call: call,
        describe: describe,
        explain: explain,
        joinHits: joinHits,
        percent: percent,
        debounce: debounce,
    };
});
