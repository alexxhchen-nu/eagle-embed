import en from "../locales/en.json" with { type: "json" };
import zh_CN from "../locales/zh_CN.json" with { type: "json" };
import zh_TW from "../locales/zh_TW.json" with { type: "json" };
import ja_JP from "../locales/ja_JP.json" with { type: "json" };

/** The same JSON files are also shipped in dist/_locales (Eagle's own i18n format), which Eagle uses for the plugin's name. */
const dicts = { en, zh_CN, zh_TW, ja_JP } as const;
export type Locale = keyof typeof dicts;
export const LOCALES = Object.keys(dicts) as Locale[];

/** Eagle's `eagle.app.locale` (en, zh_CN, ja_JP, ...) or a browser tag (zh-CN, zh-Hant-TW, ja). Anything unsupported is English. */
export function resolveLocale(raw: unknown): Locale {
    const s = String(raw ?? "").replace("-", "_");
    if (s in dicts) return s as Locale;
    const lower = s.toLowerCase();
    if (lower.startsWith("zh")) return /tw|hk|mo|hant/.test(lower) ? "zh_TW" : "zh_CN";
    if (lower.startsWith("ja")) return "ja_JP";
    return "en";
}

let current: Locale = "en";

export function setLocale(l: Locale): void {
    current = l;
}

export function getLocale(): Locale {
    return current;
}

function lookup(dict: unknown, key: string): string | undefined {
    let node: unknown = dict;
    for (const part of key.split(".")) {
        if (node === null || typeof node !== "object") return undefined;
        node = (node as Record<string, unknown>)[part];
    }
    return typeof node === "string" ? node : undefined;
}

/** Translates `key` (dotted path) with `{name}` placeholders; falls back to English, then to the key itself. */
export function t(key: string, vars?: Record<string, string | number>): string {
    const text = lookup(dicts[current], key) ?? lookup(dicts.en, key) ?? key;
    return vars ? text.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m)) : text;
}
