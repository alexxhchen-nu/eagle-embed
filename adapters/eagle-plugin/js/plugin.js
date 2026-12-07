/* Semantic Search: an Eagle window plugin. It holds no search logic: it asks the local `serve` interface
 * (docs/DESIGN.md section 4), shows the hits as Eagle items, and selects them in Eagle on click. */
(function () {
    "use strict";

    var API = window.SearchApi;
    var STORE_KEY = "eagleEmbed.serveUrl";
    var K = 24;

    var $ = function (id) { return document.getElementById(id); };
    var el = {
        form: $("searchForm"), q: $("q"), go: $("go"), gear: $("gear"), dot: $("dot"),
        settings: $("settings"), base: $("base"), saveBase: $("saveBase"), settingsMsg: $("settingsMsg"),
        bar: $("bar"), back: $("back"), summary: $("summary"), selectAll: $("selectAll"),
        message: $("message"), grid: $("grid"),
    };

    var state = { base: API.DEFAULT_BASE, seq: 0, ids: [], previous: null, current: null };

    function log(level, msg) {
        try { eagle.log[level](msg); } catch (e) { /* not inside Eagle (tests) */ }
    }

    // ---------------------------------------------------------------- settings

    function loadBase() {
        var saved = API.normalizeBase(localStorage.getItem(STORE_KEY));
        state.base = saved || API.DEFAULT_BASE;
        el.base.value = state.base;
    }

    function saveBase() {
        var base = API.normalizeBase(el.base.value);
        if (!base) {
            el.settingsMsg.textContent = "Use an address on this computer, for example http://127.0.0.1:8737";
            return;
        }
        state.base = base;
        localStorage.setItem(STORE_KEY, base);
        el.base.value = base;
        el.settingsMsg.textContent = "Saved.";
        checkHealth();
    }

    // ------------------------------------------------------------------ health

    function checkHealth() {
        return API.call(fetch, API.healthUrl(state.base)).then(function (r) {
            el.dot.classList.remove("ok", "bad");
            if (!r.ok) {
                el.dot.classList.add("bad");
                el.dot.title = API.explain(r, state.base);
                return r;
            }
            var h = r.body;
            el.dot.classList.add(h.vectors > 0 ? "ok" : "bad");
            el.dot.title = h.model + " @ " + h.dim + ", " + h.vectors + " images indexed" + (h.eagle ? "" : " (Eagle API unreachable)");
            return r;
        });
    }

    // ----------------------------------------------------------------- results

    function setMessage(text, isError) {
        el.message.textContent = text || "";
        el.message.classList.toggle("error", !!isError);
        el.message.hidden = !text;
    }

    function clearResults() {
        el.grid.textContent = "";
        el.bar.hidden = true;
        state.ids = [];
    }

    function card(hit) {
        var wrap = document.createElement("div");
        wrap.className = "card";
        wrap.setAttribute("role", "listitem");
        wrap.dataset.id = hit.id;

        var pick = document.createElement("button");
        pick.type = "button";
        pick.className = "pick";
        pick.setAttribute("aria-label", "Select " + hit.name + " in Eagle");
        var img = document.createElement("img");
        img.className = "thumb";
        img.alt = "";
        img.loading = "lazy";
        if (hit.thumbnailURL) img.src = hit.thumbnailURL;
        var meta = document.createElement("div");
        meta.className = "meta";
        var name = document.createElement("div");
        name.className = "name";
        name.textContent = hit.name;
        name.title = hit.name;
        var score = document.createElement("div");
        score.className = "score";
        score.textContent = API.percent(hit.score) + " similar";
        meta.append(name, score);
        pick.append(img, meta);
        pick.addEventListener("click", function () { selectInEagle([hit.id]); });

        var sim = document.createElement("button");
        sim.type = "button";
        sim.className = "similar";
        sim.textContent = "Similar";
        sim.title = "Find more like this";
        sim.addEventListener("click", function () { runLike(hit.id, hit.name); });

        wrap.append(pick, sim);
        return wrap;
    }

    function markSelected(ids) {
        Array.prototype.forEach.call(el.grid.children, function (c) {
            c.classList.toggle("selected", ids.indexOf(c.dataset.id) !== -1);
        });
    }

    function selectInEagle(ids) {
        return eagle.item.select(ids).then(
            function () { markSelected(ids); },
            function (e) { log("error", "select failed: " + e); }
        );
    }

    function show(outcome, title) {
        var hits = (outcome.body && outcome.body.results) || [];
        var ids = hits.map(function (h) { return h.id; });
        if (!ids.length) {
            clearResults();
            setMessage("Nothing found.");
            return Promise.resolve();
        }
        return eagle.item.getByIds(ids).then(function (items) {
            var joined = API.joinHits(hits, items);
            clearResults();
            if (!joined.length) {
                setMessage("The matches are no longer in the library. Run `eagle_embed.py index` to refresh.");
                return;
            }
            setMessage("");
            state.ids = joined.map(function (h) { return h.id; });
            joined.forEach(function (h) { el.grid.appendChild(card(h)); });
            el.summary.textContent = title;
            el.summary.title = title;
            el.bar.hidden = false;
            el.back.hidden = !state.previous;
        });
    }

    function fail(outcome) {
        clearResults();
        setMessage(API.explain(outcome, state.base), true);
        checkHealth();
    }

    function runSearch(text) {
        var q = (text || "").trim();
        if (!q) return Promise.resolve();
        var seq = ++state.seq;
        state.previous = null;
        state.current = { type: "search", q: q };
        setMessage("Searching…");
        return API.call(fetch, API.searchUrl(state.base, q, K)).then(function (r) {
            if (seq !== state.seq) return; // a newer request replaced this one
            return r.ok ? show(r, "“" + q + "”") : fail(r);
        });
    }

    function runLike(id, name) {
        var seq = ++state.seq;
        state.previous = state.current && state.current.type === "search" ? state.current : state.previous;
        state.current = { type: "like", id: id, name: name };
        setMessage("Searching…");
        return API.call(fetch, API.likeUrl(state.base, id, K)).then(function (r) {
            if (seq !== state.seq) return;
            return r.ok ? show(r, "Similar to “" + name + "”") : fail(r);
        });
    }

    // ------------------------------------------------------------------ wiring

    var live = API.debounce(function () { runSearch(el.q.value); }, 450);

    function applyTheme(theme) {
        var t = String(theme || "").toLowerCase();
        var dark = t === "dark" || t === "gray" || t === "purple" || t === "blue" ||
            (t === "auto" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
        document.documentElement.dataset.theme = dark ? "dark" : "light";
    }

    el.form.addEventListener("submit", function (e) { e.preventDefault(); live.cancel(); runSearch(el.q.value); });
    el.q.addEventListener("input", function () { if (el.q.value.trim().length >= 2) live(); });
    el.gear.addEventListener("click", function () {
        var open = el.settings.hidden;
        el.settings.hidden = !open;
        el.gear.setAttribute("aria-expanded", String(open));
    });
    el.saveBase.addEventListener("click", saveBase);
    el.base.addEventListener("keydown", function (e) { if (e.key === "Enter") saveBase(); });
    el.back.addEventListener("click", function () { if (state.previous) { el.q.value = state.previous.q; runSearch(state.previous.q); } });
    el.selectAll.addEventListener("click", function () { selectInEagle(state.ids); });

    function init() {
        loadBase();
        setMessage("Describe what you are looking for. Works in any language.");
        checkHealth();
        el.q.focus();
    }

    if (typeof eagle !== "undefined") {
        eagle.onPluginCreate(function () {
            try { applyTheme(eagle.app && eagle.app.theme); } catch (e) { applyTheme("auto"); }
            init();
        });
        eagle.onPluginShow(function () { el.q.focus(); checkHealth(); });
        eagle.onThemeChanged(applyTheme);
    } else {
        applyTheme("auto");
        init();
    }
})();
