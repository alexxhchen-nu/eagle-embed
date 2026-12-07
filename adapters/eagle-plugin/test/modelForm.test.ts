import test from "node:test";
import assert from "node:assert/strict";
import type { ConfigReply, EmbedField } from "../src/lib/api.ts";
import { changeModel, changeProvider, dimRange, keyStatus, modelsOf, toForm, toSettings, validate, type FormContext } from "../src/lib/modelForm.ts";

const catalog: ConfigReply["catalog"] = {
    gemini: {
        defaults: { model: "gemini-embedding-2", dim: 1536, api_key_env: "GEMINI_API_KEY", base_url: "https://generativelanguage.googleapis.com/v1beta" },
        models: { "gemini-embedding-2": [128, 3072] },
    },
    jina: {
        defaults: { model: "jina-embeddings-v4", dim: 1024, api_key_env: "JINA_API_KEY", base_url: "https://api.jina.ai/v1" },
        models: { "jina-embeddings-v4": [1, 2048], "jina-clip-v2": [1, 1024] },
    },
};

const embed = { provider: "gemini", model: "gemini-embedding-2", dim: 1536, base_url: catalog.gemini.defaults.base_url, api_key_env: "GEMINI_API_KEY" };
const ctx = (locked: EmbedField[] = []): FormContext => ({ catalog, embed, locked });

test("the form the service reports is valid, and round-trips to the settings it came from", () => {
    const form = toForm(embed);
    assert.deepEqual(validate(form, ctx()), {});
    assert.deepEqual(toSettings(form), embed);
});

test("dim must be a whole number inside the model's range", () => {
    const base = toForm(embed);
    for (const [dim, key] of [["", "model.err.dimInt"], ["12.5", "model.err.dimInt"], ["abc", "model.err.dimInt"], ["-5", "model.err.dimInt"], ["127", "model.err.dimRange"], ["3073", "model.err.dimRange"]]) {
        assert.equal(validate({ ...base, dim }, ctx()).dim?.key, key, dim);
    }
    assert.deepEqual(validate({ ...base, dim: "3073" }, ctx()).dim?.vars, { min: 128, max: 3072 });
    assert.equal(validate({ ...base, dim: "128" }, ctx()).dim, undefined);
    assert.equal(validate({ ...base, dim: "3072" }, ctx()).dim, undefined);
});

test("the model must belong to the provider, and the provider must exist", () => {
    const base = toForm(embed);
    assert.equal(validate({ ...base, model: "jina-clip-v2" }, ctx()).model?.key, "model.err.model");
    assert.equal(validate({ ...base, provider: "openai" }, ctx()).provider?.key, "model.err.provider");
    assert.deepEqual(modelsOf(catalog, "jina"), ["jina-embeddings-v4", "jina-clip-v2"]);
    assert.deepEqual(modelsOf(catalog, "nope"), []);
    assert.deepEqual(dimRange(catalog, "jina", "jina-clip-v2"), [1, 1024]);
    assert.equal(dimRange(catalog, "jina", "gemini-embedding-2"), null);
});

test("api_key_env must be a variable NAME, never a key; base_url must be http(s)", () => {
    const base = toForm(embed);
    for (const bad of ["gemini_api_key", "1KEY", "", "AIza-secret-key", "MY KEY"]) {
        assert.equal(validate({ ...base, api_key_env: bad }, ctx()).api_key_env?.key, "model.err.keyEnv", bad);
    }
    assert.equal(validate({ ...base, api_key_env: "MY_KEY_2" }, ctx()).api_key_env, undefined);
    for (const bad of ["", "ftp://x", "api.jina.ai/v1", "https://", "javascript:alert(1)", "http://a b"]) {
        assert.equal(validate({ ...base, base_url: bad }, ctx()).base_url?.key, "model.err.url", bad);
    }
    assert.equal(validate({ ...base, base_url: "http://127.0.0.1:9000/v1" }, ctx()).base_url, undefined);
});

test("a field forced by the environment cannot differ from the value in effect", () => {
    const locked = ctx(["model", "dim"]);
    const base = toForm(embed);
    assert.deepEqual(validate(base, locked), {});
    assert.equal(validate({ ...base, dim: "1024" }, locked).dim?.key, "model.err.locked");
});

test("changing the provider takes its defaults, except for forced fields", () => {
    const form = toForm(embed);
    assert.deepEqual(changeProvider(form, "jina", ctx()), {
        provider: "jina", model: "jina-embeddings-v4", dim: "1024", base_url: "https://api.jina.ai/v1", api_key_env: "JINA_API_KEY",
    });
    const kept = changeProvider(form, "jina", ctx(["api_key_env", "dim"]));
    assert.equal(kept.api_key_env, "GEMINI_API_KEY");
    assert.equal(kept.dim, "1536");
    assert.equal(kept.model, "jina-embeddings-v4");
    assert.equal(changeProvider(form, "jina", ctx(["provider"])), form);
    assert.equal(changeProvider(form, "unknown", ctx()), form);
});

test("changing the model keeps a dimension that still fits and otherwise moves it into range", () => {
    const jina = changeProvider(toForm(embed), "jina", ctx()); // dim 1024, model v4 (1..2048)
    assert.equal(changeModel({ ...jina, dim: "512" }, "jina-clip-v2", ctx()).dim, "512");
    assert.equal(changeModel({ ...jina, dim: "1536" }, "jina-clip-v2", ctx()).dim, "1024");
    assert.equal(changeModel({ ...jina, dim: "" }, "jina-clip-v2", ctx()).dim, "1024");
    assert.equal(changeModel({ ...jina, dim: "1536" }, "jina-clip-v2", ctx()).model, "jina-clip-v2");
    assert.equal(changeModel({ ...jina, dim: "1536" }, "jina-clip-v2", ctx(["dim"])).dim, "1536");
    assert.equal(changeModel(jina, "jina-clip-v2", ctx(["model"])), jina);
});

test("key status: typed wins; a saved key counts only for the variable it was found under", () => {
    const form = toForm(embed);
    assert.equal(keyStatus({ embed, key_present: true }, form, "sk-x"), "typed");
    assert.equal(keyStatus({ embed, key_present: true }, form, ""), "saved");
    assert.equal(keyStatus({ embed, key_present: false }, form, ""), "missing");
    assert.equal(keyStatus({ embed, key_present: true }, { ...form, api_key_env: "OTHER_KEY" }, ""), "missing");
});
