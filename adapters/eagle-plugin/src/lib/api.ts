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

/** What `call` hands to fetch besides the URL. The read-only routes pass nothing. */
export interface RequestOptions {
    method?: string;
    headers?: Record<string, string>;
    body?: string;
}

export interface FetchReply {
    status: number;
    json(): Promise<unknown>;
}

export type FetchFn = (url: string, init?: RequestOptions) => Promise<FetchReply>;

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
export async function call<T = unknown>(fetchFn: FetchFn, url: string, init?: RequestOptions): Promise<Outcome<T>> {
    let res: FetchReply;
    try {
        res = init ? await fetchFn(url, init) : await fetchFn(url);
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
    else if (status === 401) message = "The access token is missing or wrong.";
    else if (status === 403) message = detail || "The service refused this request.";
    else if (status === 404) message = detail || "Not found.";
    else if (status === 409) message = detail || "Several items match.";
    else if (status === 413) message = "The request was too large.";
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

/* ---- Model settings: the token-protected /config routes (docs/DESIGN.md section 4) ---- */

export const TOKEN_HEADER = "X-Embed-Token";

export interface EmbedSettings {
    provider: string;
    model: string;
    dim: number;
    base_url: string;
    api_key_env: string;
}

export type EmbedField = keyof EmbedSettings;

export interface ProviderCatalog {
    defaults: Omit<EmbedSettings, "provider">;
    /** model name -> [smallest, largest] dimension */
    models: Record<string, [number, number]>;
}

export interface ConfigReply {
    embed: EmbedSettings;
    key_present: boolean;
    sources: Record<EmbedField, "env" | "file" | "default">;
    locked: EmbedField[];
    catalog: Record<string, ProviderCatalog>;
    config_path: string;
    secrets_path: string;
    running: { model: string; dim: number };
    vectors: number;
}

export interface SaveReply extends ConfigReply {
    reindex_needed: boolean;
}

export interface TestReply {
    ok: boolean;
    lines: string[];
}

export interface ConfigBody {
    embed: EmbedSettings;
    api_key?: string;
}

export function configUrl(base: string): string {
    return `${base}/config`;
}

export function configTestUrl(base: string): string {
    return `${base}/config/test`;
}

export function configReloadUrl(base: string): string {
    return `${base}/config/reload`;
}

/** A pasted token without the whitespace and non-ASCII that would make fetch throw on the header. */
export function cleanToken(raw: unknown): string {
    return String(raw ?? "").replace(/[^\x21-\x7e]/g, "");
}

/** The fetch options for a /config route: the token header, and a JSON body when there is one. */
export function jsonRequest(method: "GET" | "POST" | "PUT", token: string, body?: unknown): RequestOptions {
    const headers: Record<string, string> = {};
    const t = cleanToken(token);
    if (t) headers[TOKEN_HEADER] = t;
    if (body === undefined) return { method, headers };
    headers["Content-Type"] = "application/json";
    return { method, headers, body: JSON.stringify(body) };
}

/** The body of /config/test and PUT /config. The key is sent only when one was typed, and is never part of `embed`. */
export function configBody(embed: EmbedSettings, apiKey: string): ConfigBody {
    return apiKey ? { embed, api_key: apiKey } : { embed };
}

export function getConfig(f: FetchFn, base: string, token: string): Promise<Outcome<ConfigReply>> {
    return call<ConfigReply>(f, configUrl(base), jsonRequest("GET", token));
}

export function reloadConfig(f: FetchFn, base: string, token: string): Promise<Outcome<ConfigReply>> {
    return call<ConfigReply>(f, configReloadUrl(base), jsonRequest("POST", token));
}

export function testConfig(f: FetchFn, base: string, token: string, embed: EmbedSettings, apiKey: string): Promise<Outcome<TestReply>> {
    return call<TestReply>(f, configTestUrl(base), jsonRequest("POST", token, configBody(embed, apiKey)));
}

export function saveConfig(f: FetchFn, base: string, token: string, embed: EmbedSettings, apiKey: string): Promise<Outcome<SaveReply>> {
    return call<SaveReply>(f, configUrl(base), jsonRequest("PUT", token, configBody(embed, apiKey)));
}

/* ---- Index runs: the token-protected POST /index and GET /index/status ---- */

export type IndexState = "idle" | "running" | "done" | "failed" | "busy";

/** Why a run failed: Eagle's local API did not answer, the embedding provider refused, or anything else. */
export type IndexFailure = "eagle" | "embedder" | "other";

export interface IndexStatus {
    state: IndexState;
    /** Images in the library. */
    total: number;
    /** How many needed embedding when the run started. */
    todo: number;
    /** Done so far. */
    embedded: number;
    /** Thumbnails that could not be read. */
    failed: number;
    /** Vectors dropped for images that left the library. */
    removed: number;
    reason: IndexFailure | null;
    error: string | null;
    /** Epoch seconds. */
    finished_at: number | null;
}

/** The 409 body of POST /index: `running` is a run in this service, `busy` is another process (CLI, watcher) holding the index lock. */
export interface IndexConflict {
    error: string;
    state: "running" | "busy";
}

export function indexUrl(base: string): string {
    return `${base}/index`;
}

export function indexStatusUrl(base: string): string {
    return `${base}/index/status`;
}

/** Starts one index run. 202 carries the status (`running`); 409 comes back as a failed Outcome whose body is an IndexConflict. */
export function startIndex(f: FetchFn, base: string, token: string): Promise<Outcome<IndexStatus | IndexConflict>> {
    return call<IndexStatus | IndexConflict>(f, indexUrl(base), jsonRequest("POST", token));
}

export function getIndexStatus(f: FetchFn, base: string, token: string): Promise<Outcome<IndexStatus>> {
    return call<IndexStatus>(f, indexStatusUrl(base), jsonRequest("GET", token));
}

/** `running` or `busy` when the outcome is the 409 of POST /index; null for anything else. */
export function conflictState(outcome: Outcome<unknown>): IndexConflict["state"] | null {
    if (outcome.status !== 409) return null;
    const state = (outcome.body as { state?: unknown } | null)?.state;
    return state === "running" || state === "busy" ? state : null;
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
