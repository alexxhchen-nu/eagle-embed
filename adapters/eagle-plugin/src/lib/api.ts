/* Pure logic of the Semantic Search plugin: URLs, reply handling, ordering. No DOM and no `eagle` global,
 * so it runs unchanged under `node --test`. The contract it speaks is docs/DESIGN.md section 4 (the `serve` interface). */

export const DEFAULT_BASE = "http://127.0.0.1:8737";

const LOOPBACK = ["127.0.0.1", "localhost", "[::1]", "::1"];

export interface Outcome<T = unknown> {
    ok: boolean;
    status: number;
    body: T | null;
    message: string;
}

export interface Hit {
    id: string;
    name?: string;
    score: number;
}

export interface EagleItem {
    id: string;
    name?: string;
    thumbnailURL?: string;
}

export interface JoinedHit {
    id: string;
    name: string;
    score: number;
    thumbnailURL?: string;
}

export interface Health {
    model: string;
    dim: number;
    vectors: number;
    eagle?: boolean;
}

export interface SearchReply {
    results: Hit[];
}

export type FetchFn = (url: string) => Promise<{ status: number; json(): Promise<unknown> }>;

/** A usable service address, or null. Only loopback http(s) is accepted: queries must never leave this PC. */
export function normalizeBase(raw: unknown): string | null {
    let u: URL;
    try {
        u = new URL(String(raw ?? "").trim());
    } catch {
        return null;
    }
    if (u.protocol !== "http:" && u.protocol !== "https:") return null;
    if (!LOOPBACK.includes(u.hostname)) return null;
    return u.origin;
}

export function searchUrl(base: string, q: string, k?: number): string {
    return `${base}/search?q=${encodeURIComponent(q)}&k=${k || 24}`;
}

export function likeUrl(base: string, id: string, k?: number): string {
    return `${base}/like?id=${encodeURIComponent(id)}&k=${k || 24}`;
}

export function healthUrl(base: string): string {
    return `${base}/health`;
}

/** Calls `fetchFn(url)` and turns every outcome into {ok, status, body, message}. Never throws. */
export async function call<T = unknown>(fetchFn: FetchFn, url: string): Promise<Outcome<T>> {
    let res: Awaited<ReturnType<FetchFn>>;
    try {
        res = await fetchFn(url);
    } catch {
        return { ok: false, status: 0, body: null, message: "unreachable" };
    }
    let body: unknown;
    try {
        body = await res.json();
    } catch {
        return { ok: false, status: res.status, body: null, message: "The service sent a reply that is not JSON." };
    }
    return describe(res.status, body) as Outcome<T>;
}

export function describe(status: number, body: unknown): Outcome {
    if (status >= 200 && status < 300) return { ok: true, status, body, message: "" };
    const err = (body as { error?: unknown } | null)?.error;
    const detail = err ? String(err) : "";
    let message: string;
    if (status === 400) message = detail || "The request was not valid.";
    else if (status === 404) message = detail || "Not found.";
    else if (status === 409) message = detail || "Several items match.";
    else if (status === 502) message = "The embedding service failed: " + detail;
    else if (status === 503) message = detail || "Nothing is indexed yet. Run `eagle_embed.py index`.";
    else message = "Unexpected reply (HTTP " + status + "). " + detail;
    return { ok: false, status, body, message };
}

/** Explains a failed call to the user. `unreachable` means the service is not running. */
export function explain(outcome: Outcome, base: string): string {
    if (outcome.message === "unreachable") {
        return "The search service is not running at " + base + ". Start it with: uv run --script eagle_embed.py serve";
    }
    return outcome.message;
}

/** Hits from a serve reply joined with the Eagle items, in the service's order; hits Eagle no longer has are dropped. */
export function joinHits(hits: Hit[] | null | undefined, items: EagleItem[] | null | undefined): JoinedHit[] {
    const byId = new Map<string, EagleItem>();
    for (const it of items ?? []) if (it && it.id) byId.set(it.id, it);
    const out: JoinedHit[] = [];
    for (const h of hits ?? []) {
        const it = byId.get(h.id);
        if (it) out.push({ id: h.id, name: it.name || h.name || "", score: h.score, thumbnailURL: it.thumbnailURL });
    }
    return out;
}

export function percent(score: number): string {
    return Math.round(Math.max(0, Math.min(1, score)) * 100) + "%";
}

interface Timers {
    setTimeout?: (fn: () => void, ms: number) => unknown;
    clearTimeout?: (handle: unknown) => void;
}

export interface Debounced<A extends unknown[]> {
    (...args: A): void;
    cancel(): void;
}

export function debounce<A extends unknown[]>(fn: (...args: A) => void, ms: number, timers?: Timers): Debounced<A> {
    let t: unknown = null;
    const set = timers?.setTimeout ?? ((f: () => void, m: number) => setTimeout(f, m));
    const clear = timers?.clearTimeout ?? ((h: unknown) => clearTimeout(h as ReturnType<typeof setTimeout>));
    const wrapped = ((...args: A) => {
        if (t !== null) clear(t);
        t = set(() => {
            t = null;
            fn(...args);
        }, ms);
    }) as Debounced<A>;
    wrapped.cancel = () => {
        if (t !== null) clear(t);
        t = null;
    };
    return wrapped;
}
