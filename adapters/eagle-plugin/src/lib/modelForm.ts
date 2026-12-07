/* Pure logic of the "In plugin" model form: the draft values, their checks and how they follow each other. No DOM, no
 * translation: problems are keys the component translates. The rules mirror config.load in eagle_search/config.py; the
 * service checks them again, these only save a round trip. */

import type { ConfigReply, EmbedField, EmbedSettings, ProviderCatalog } from "./api.ts";

/** What the form edits. The dimension is text while it is being typed. */
export interface FormValues {
    provider: string;
    model: string;
    dim: string;
    base_url: string;
    api_key_env: string;
}

export interface Problem {
    key: string;
    vars?: Record<string, number>;
}

export type Problems = Partial<Record<EmbedField, Problem>>;

/** The part of GET /config the form depends on. */
export type FormContext = Pick<ConfigReply, "catalog" | "embed" | "locked">;

export const KEY_ENV = /^[A-Z][A-Z0-9_]*$/;

/** The environment variable that forces each field (docs/DESIGN.md section 4). */
export const ENV_NAME: Record<EmbedField, string> = {
    provider: "EAGLE_EMBED_PROVIDER",
    model: "EAGLE_EMBED_MODEL",
    dim: "EAGLE_EMBED_DIM",
    base_url: "EAGLE_EMBED_BASE_URL",
    api_key_env: "EAGLE_EMBED_API_KEY_ENV",
};

export function toForm(e: EmbedSettings): FormValues {
    return { provider: e.provider, model: e.model, dim: String(e.dim), base_url: e.base_url, api_key_env: e.api_key_env };
}

/** The settings to send. Only meaningful when `validate` found no problem. */
export function toSettings(f: FormValues): EmbedSettings {
    return { provider: f.provider, model: f.model, dim: Number(f.dim), base_url: f.base_url.trim(), api_key_env: f.api_key_env.trim() };
}

/** The models a provider offers, in the catalog's order. */
export function modelsOf(catalog: Record<string, ProviderCatalog>, provider: string): string[] {
    return Object.keys(catalog[provider]?.models ?? {});
}

export function dimRange(catalog: Record<string, ProviderCatalog>, provider: string, model: string): [number, number] | null {
    return catalog[provider]?.models[model] ?? null;
}

export function validate(f: FormValues, ctx: FormContext): Problems {
    const out: Problems = {};
    const { catalog } = ctx;
    if (!(f.provider in catalog)) out.provider = { key: "model.err.provider" };

    const range = dimRange(catalog, f.provider, f.model);
    if (!range) out.model = { key: "model.err.model" };

    const dim = f.dim.trim();
    if (!/^\d+$/.test(dim)) out.dim = { key: "model.err.dimInt" };
    else if (range && (Number(dim) < range[0] || Number(dim) > range[1])) out.dim = { key: "model.err.dimRange", vars: { min: range[0], max: range[1] } };

    if (!KEY_ENV.test(f.api_key_env.trim())) out.api_key_env = { key: "model.err.keyEnv" };

    const url = f.base_url.trim();
    if (!isHttpUrl(url)) out.base_url = { key: "model.err.url" };

    // A forced field cannot change, whatever else is wrong with it.
    const now = toForm(ctx.embed);
    for (const field of ctx.locked) if (f[field].trim() !== now[field]) out[field] = { key: "model.err.locked" };
    return out;
}

function isHttpUrl(s: string): boolean {
    if (!/^https?:\/\/\S+$/.test(s)) return false;
    try {
        return Boolean(new URL(s).hostname);
    } catch {
        return false;
    }
}

/** Another provider: every field that is not forced takes that provider's defaults. */
export function changeProvider(f: FormValues, provider: string, ctx: FormContext): FormValues {
    const d = ctx.catalog[provider]?.defaults;
    if (!d || ctx.locked.includes("provider")) return f;
    const free = (field: EmbedField, value: string) => (ctx.locked.includes(field) ? f[field] : value);
    return {
        provider,
        model: free("model", d.model),
        dim: free("dim", String(d.dim)),
        base_url: free("base_url", d.base_url),
        api_key_env: free("api_key_env", d.api_key_env),
    };
}

/** Another model: the dimension moves to the nearest allowed value when the old one does not fit it. */
export function changeModel(f: FormValues, model: string, ctx: FormContext): FormValues {
    if (ctx.locked.includes("model")) return f;
    const next = { ...f, model };
    const range = dimRange(ctx.catalog, f.provider, model);
    if (!range || ctx.locked.includes("dim")) return next;
    const dim = Number(f.dim);
    if (/^\d+$/.test(f.dim.trim()) && dim >= range[0] && dim <= range[1]) return next;
    const fallback = Number(ctx.catalog[f.provider].defaults.dim);
    const pick = model === ctx.catalog[f.provider].defaults.model ? fallback : Number.isFinite(dim) && /^\d+$/.test(f.dim.trim()) ? dim : range[1];
    return { ...next, dim: String(Math.min(range[1], Math.max(range[0], pick))) };
}

export type KeyStatus = "typed" | "saved" | "missing";

/** Whether a key will be available for the variable the form names. The key itself is never known here. */
export function keyStatus(config: Pick<ConfigReply, "embed" | "key_present">, f: FormValues, typed: string): KeyStatus {
    if (typed) return "typed";
    return config.key_present && f.api_key_env.trim() === config.embed.api_key_env ? "saved" : "missing";
}
