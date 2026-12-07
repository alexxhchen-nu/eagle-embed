import { useCallback, useEffect, useRef, useState } from "react";
import * as API from "./api.ts";
import { getItems, log, selectItems } from "./host.ts";
import { t } from "./translate.ts";

const STORE_KEY = "eagleEmbed.serveUrl";
const K = 24;

export type View =
    | { kind: "idle" }
    | { kind: "loading" }
    | { kind: "error"; message: string }
    | { kind: "empty"; message: string }
    | { kind: "results"; title: string; hits: API.JoinedHit[] };

export type HealthState =
    | { state: "checking"; detail: string }
    | { state: "ok" | "empty" | "down"; detail: string; vectors?: number };

type Current = { type: "search"; q: string } | { type: "like"; id: string; name: string };

const doFetch: API.FetchFn = (url) => fetch(url);

/** Our own wording for "the service is not running"; every other message comes from the service itself. */
function explain(outcome: API.Outcome, base: string): string {
    return outcome.message === "unreachable" ? t("error.unreachable", { base }) : API.explain(outcome, base);
}

function loadBase(): string {
    return API.normalizeBase(localStorage.getItem(STORE_KEY)) ?? API.DEFAULT_BASE;
}

export function useSearch() {
    const [base, setBase] = useState(loadBase);
    const baseRef = useRef(base);
    baseRef.current = base;

    const [view, setView] = useState<View>({ kind: "idle" });
    const [selected, setSelected] = useState<string[]>([]);
    const selectedRef = useRef<string[]>([]);
    selectedRef.current = selected;
    const [health, setHealth] = useState<HealthState>({ state: "checking", detail: t("status.checkingDetail") });
    const [previous, setPrevious] = useState<{ q: string } | null>(null);

    const seq = useRef(0);
    const current = useRef<Current | null>(null);
    const previousRef = useRef<{ q: string } | null>(null);

    const checkHealth = useCallback(async () => {
        const b = baseRef.current;
        const r = await API.call<API.Health>(doFetch, API.healthUrl(b));
        if (!r.ok || !r.body) {
            const next: HealthState = { state: "down", detail: explain(r, b) };
            setHealth(next);
            return next;
        }
        const h = r.body;
        const next: HealthState = {
            state: h.vectors > 0 ? "ok" : "empty",
            vectors: h.vectors,
            detail: t("status.detail", { model: h.model, dim: h.dim, n: h.vectors }) + (h.eagle ? "" : " " + t("status.eagleDown")),
        };
        setHealth(next);
        return next;
    }, []);

    useEffect(() => {
        void checkHealth();
    }, [checkHealth]);

    const show = useCallback(async (outcome: API.Outcome<API.SearchReply>, title: string, mySeq: number) => {
        const hits = outcome.body?.results ?? [];
        if (!hits.length) {
            setSelected([]);
            setView({ kind: "empty", message: t("empty.nothing") });
            return;
        }
        const items = await getItems(hits.map((h) => h.id));
        if (mySeq !== seq.current) return;
        const joined = API.joinHits(hits, items);
        setSelected([]);
        if (!joined.length) {
            setView({ kind: "empty", message: t("empty.gone") });
            return;
        }
        setView({ kind: "results", title, hits: joined });
    }, []);

    const fail = useCallback(
        (outcome: API.Outcome) => {
            setSelected([]);
            setView({ kind: "error", message: explain(outcome, baseRef.current) });
            void checkHealth();
        },
        [checkHealth],
    );

    const search = useCallback(
        async (text: string) => {
            const q = text.trim();
            if (!q) return;
            const mySeq = ++seq.current;
            previousRef.current = null;
            setPrevious(null);
            current.current = { type: "search", q };
            setView({ kind: "loading" });
            const r = await API.call<API.SearchReply>(doFetch, API.searchUrl(baseRef.current, q, K));
            if (mySeq !== seq.current) return; // a newer request replaced this one
            if (r.ok) await show(r, t("results.query", { q }), mySeq);
            else fail(r);
        },
        [fail, show],
    );

    const like = useCallback(
        async (id: string, name: string) => {
            const mySeq = ++seq.current;
            const cur = current.current;
            if (cur && cur.type === "search") {
                previousRef.current = { q: cur.q };
                setPrevious({ q: cur.q });
            }
            current.current = { type: "like", id, name };
            setView({ kind: "loading" });
            const r = await API.call<API.SearchReply>(doFetch, API.likeUrl(baseRef.current, id, K));
            if (mySeq !== seq.current) return;
            if (r.ok) await show(r, t("results.similarTo", { name }), mySeq);
            else fail(r);
        },
        [fail, show],
    );

    const select = useCallback(async (ids: string[]) => {
        try {
            await selectItems(ids);
            setSelected(ids);
        } catch (e) {
            log("error", "select failed: " + e);
        }
    }, []);

    /** Saves a new service address; returns an error message, or null when saved. */
    const saveBase = useCallback(
        (raw: string): string | null => {
            const next = API.normalizeBase(raw);
            if (!next) return t("error.badAddress");
            localStorage.setItem(STORE_KEY, next);
            baseRef.current = next;
            setBase(next);
            void checkHealth();
            return null;
        },
        [checkHealth],
    );

    /** Click on a card: select it, or take it out of the selection when it is already in. Eagle's select() replaces the selection, so we send the new whole. */
    const toggle = useCallback(
        async (id: string) => {
            await select(selectedRef.current.includes(id) ? selectedRef.current.filter((x) => x !== id) : [...selectedRef.current, id]);
        },
        [select],
    );

    const clearSelection = useCallback(() => select([]), [select]);

    return { base, view, selected, health, previous, search, like, select, toggle, clearSelection, saveBase, checkHealth };
}
