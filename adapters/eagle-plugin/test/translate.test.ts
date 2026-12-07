import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { LOCALES, resolveLocale, setLocale, t } from "../src/lib/translate.ts";

const dir = path.join(import.meta.dirname, "..", "src", "locales");
const load = (name: string) => JSON.parse(fs.readFileSync(path.join(dir, name + ".json"), "utf8"));
const keys = (o: unknown, prefix = ""): string[] =>
    Object.entries(o as Record<string, unknown>).flatMap(([k, v]) => (typeof v === "object" && v ? keys(v, prefix + k + ".") : [prefix + k]));
const slots = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

test("every language has exactly the keys of English, with the same {placeholders}", () => {
    const en = load("en");
    for (const l of LOCALES) {
        const d = load(l);
        assert.deepEqual(keys(d).sort(), keys(en).sort(), l);
        for (const k of keys(en)) {
            const get = (o: any) => k.split(".").reduce((n, p) => n[p], o) as string;
            assert.deepEqual(slots(get(d)), slots(get(en)), `${l} ${k}`);
        }
    }
});

test("resolveLocale maps Eagle's codes and browser tags, and sends anything else to English", () => {
    const cases: Array<[string, string]> = [
        ["en", "en"], ["zh_CN", "zh_CN"], ["zh_TW", "zh_TW"], ["ja_JP", "ja_JP"],
        ["zh-CN", "zh_CN"], ["zh", "zh_CN"], ["zh-Hans", "zh_CN"], ["zh-TW", "zh_TW"], ["zh-HK", "zh_TW"], ["zh-Hant", "zh_TW"],
        ["ja", "ja_JP"], ["en-US", "en"], ["ko_KR", "en"], ["de_DE", "en"], ["", "en"],
    ];
    for (const [raw, want] of cases) assert.equal(resolveLocale(raw), want, raw);
    assert.equal(resolveLocale(undefined), "en");
});

test("t fills placeholders, follows the locale, and never throws on a missing key", () => {
    setLocale("zh_CN");
    assert.equal(t("status.ok", { n: 912 }), "已索引 912");
    setLocale("en");
    assert.equal(t("status.ok", { n: 912 }), "912 indexed");
    assert.equal(t("no.such.key"), "no.such.key");
    assert.equal(t("card.similar"), "{pct} similar");
});
