import { Fragment, useEffect, useState, type ReactNode } from "react";
import { Button, Input, SegmentedControl, Select } from "glisse";
import { RefreshButton } from "@/components/motion/refresh-button";
import { ProgressStatus } from "@/components/ProgressStatus";
import type { ConfigReply, EmbedField, EmbedSettings, SaveReply, TestReply } from "@/lib/api";
import { TOKEN_PATH_HINT } from "@/lib/host";
import { changeModel, changeProvider, dimRange, ENV_NAME, keyStatus, modelsOf, toForm, toSettings, validate, type FormValues, type Problem } from "@/lib/modelForm";
import { t } from "@/lib/translate";
import { useModelSettings, type ActionResult, type Mode } from "@/lib/useSettings";

/** What the user runs after the model changed: the vectors of the old one cannot be searched with the new one. */
const REINDEX_COMMAND = "uv run --script eagle_embed.py index";

interface Props {
    open: boolean;
    base: string;
    /** Called after the service switched models, so the health badge follows. */
    onChanged(): Promise<unknown>;
}

/** The settings modal's "Model" section: read the service's embedding model from its config file, or change it here. */
export function ModelSettings({ open, base, onChanged }: Props) {
    const s = useModelSettings({ open, base, onChanged });
    const modes: Array<{ value: Mode; label: string }> = [
        { value: "file", label: t("model.modeFile") },
        { value: "plugin", label: t("model.modePlugin") },
    ];

    return (
        <section className="model-section set-section" aria-labelledby="model-heading">
            <div className="flex items-center justify-between gap-3">
                <div id="model-heading" className="set-title">{t("model.title")}</div>
                <SegmentedControl
                    size="sm"
                    aria-label={t("model.mode")}
                    items={modes}
                    value={s.mode}
                    onValueChange={(v) => s.setMode(v as Mode)}
                />
            </div>

            {s.showToken && (
                <Field id="model-token" label={t("model.token")} hint={t("model.tokenHint", { path: TOKEN_PATH_HINT })}>
                    <Input
                        id="model-token"
                        type="password"
                        autoComplete="off"
                        spellCheck={false}
                        value={s.token}
                        onValueChange={s.setToken}
                        onBlur={() => void s.load()}
                        onKeyDown={(e) => { if (e.key === "Enter") void s.load(); }}
                    />
                </Field>
            )}

            {s.error && (
                <Note tone="bad">
                    <div>{s.error}</div>
                    <Button size="sm" className="mt-2" onClick={() => void s.load()} loading={s.loading}>{t("model.retry")}</Button>
                </Note>
            )}
            {!s.config && s.loading && <ProgressStatus compact label={t("model.loading")} detail={t("model.loadingDetail", { base })} />}

            {s.config && s.mode === "file" && <FileView config={s.config} reload={s.reload} />}
            {s.config && s.mode === "plugin" && <FormView config={s.config} test={s.test} save={s.save} />}
        </section>
    );
}

function Field({ id, label, hint, problem, children }: { id: string; label: string; hint?: string; problem?: Problem; children: ReactNode }) {
    const msg = problem ? t(problem.key, problem.vars) : hint;
    return (
        <div className="flex flex-col gap-1">
            <label htmlFor={id} className="text-xs text-muted-foreground">{label}</label>
            {children}
            {msg && <p id={id + "-msg"} role={problem ? "alert" : undefined} className="model-msg setting-hint text-xs" data-bad={problem ? "" : undefined}>{msg}</p>}
        </div>
    );
}

function Note({ tone, title, children }: { tone: "ok" | "bad" | "warn"; title?: string; children: ReactNode }) {
    return (
        <div className="model-note" data-tone={tone} role={tone === "ok" ? "status" : "alert"}>
            {title && <div className="font-medium">{title}</div>}
            {children}
        </div>
    );
}

/* ---- "Config file": what the service uses now, read-only ---- */

function FileView({ config, reload }: { config: ConfigReply; reload(): Promise<ActionResult<ConfigReply>> }) {
    const [failure, setFailure] = useState("");
    const rows: Array<[EmbedField, string]> = [
        ["provider", t("model.provider")],
        ["model", t("model.model")],
        ["dim", t("model.dim")],
        ["base_url", t("model.baseUrl")],
        ["api_key_env", t("model.keyEnv")],
    ];
    const { running } = config;

    return (
        <div className="flex flex-col gap-3">
            <dl className="model-grid">
                {rows.map(([field, label]) => (
                    <Fragment key={field}>
                        <dt>{label}</dt>
                        <dd>
                            <span>{String(config.embed[field])}</span>
                            <span className="source-tag" data-source={config.sources[field]}>{t("model.source." + config.sources[field])}</span>
                        </dd>
                    </Fragment>
                ))}
                <dt>{t("model.key")}</dt>
                <dd><span className="key-state" data-found={config.key_present || undefined}>{t(config.key_present ? "model.keyFound" : "model.keyNone")}</span></dd>
                <dt>{t("model.configPath")}</dt>
                <dd><code className="model-code">{config.config_path}</code></dd>
            </dl>
            <p className="setting-hint text-xs">{t("model.running", { model: running.model, dim: running.dim, n: config.vectors })}</p>
            <div className="flex items-center justify-between gap-3">
                <p className="setting-hint min-w-0 text-xs">{t("model.fileHint")}</p>
                <RefreshButton
                    className="check-btn shrink-0"
                    labels={{ refresh: t("model.reload"), refreshing: t("model.reloading"), updated: t("model.reloaded") }}
                    onRefresh={async () => {
                        const r = await reload();
                        setFailure(r.ok ? "" : r.message);
                        if (!r.ok) throw new Error(r.message); // keeps the button from claiming "Reloaded"
                    }}
                />
            </div>
            {failure && <Note tone="bad">{failure}</Note>}
        </div>
    );
}

/* ---- "In plugin": the form ---- */

type Result =
    | { kind: "test"; reply: TestReply }
    | { kind: "saved"; reply: SaveReply }
    | { kind: "failed"; message: string };

interface FormProps {
    config: ConfigReply;
    test(embed: EmbedSettings, apiKey: string): Promise<ActionResult<TestReply>>;
    save(embed: EmbedSettings, apiKey: string): Promise<ActionResult<SaveReply>>;
}

function FormView({ config, test, save }: FormProps) {
    const [form, setForm] = useState<FormValues>(() => toForm(config.embed));
    const [apiKey, setApiKey] = useState("");
    const [busy, setBusy] = useState<"test" | "save" | null>(null);
    const [result, setResult] = useState<Result | null>(null);

    // The service's answer (after Save or Reload) is the new truth; typed text is not.
    useEffect(() => {
        setForm(toForm(config.embed));
        setApiKey("");
    }, [config]);

    const problems = validate(form, config);
    const invalid = Object.keys(problems).length > 0;
    const locked = (f: EmbedField) => config.locked.includes(f);
    const lockedHint = (f: EmbedField) => (locked(f) ? t("model.locked", { name: ENV_NAME[f] }) : undefined);
    const edit = (next: FormValues) => {
        setForm(next);
        setResult((r) => (r?.kind === "saved" ? r : null)); // a test of other values says nothing about these
    };
    const set = (field: EmbedField) => (v: string) => edit({ ...form, [field]: v });

    const models = modelsOf(config.catalog, form.provider);
    const modelItems = (models.includes(form.model) ? models : [form.model, ...models]).map((m) => ({ value: m, label: m }));
    const range = dimRange(config.catalog, form.provider, form.model);
    const key = keyStatus(config, form, apiKey);

    const run = async (kind: "test" | "save") => {
        setBusy(kind);
        const embed = toSettings(form);
        if (kind === "test") {
            const r = await test(embed, apiKey);
            setResult(r.ok ? { kind: "test", reply: r.body } : { kind: "failed", message: r.message });
        } else {
            const r = await save(embed, apiKey);
            setResult(r.ok ? { kind: "saved", reply: r.body } : { kind: "failed", message: r.message });
        }
        setBusy(null);
    };

    return (
        <div className="flex flex-col gap-3">
            <Field id="model-provider" label={t("model.provider")} problem={problems.provider} hint={lockedHint("provider")}>
                <div className="model-locked" inert={locked("provider") || undefined} data-locked={locked("provider") || undefined}>
                    <SegmentedControl
                        id="model-provider"
                        size="sm"
                        aria-label={t("model.provider")}
                        items={Object.keys(config.catalog).map((p) => ({ value: p, label: p }))}
                        value={form.provider}
                        onValueChange={(p) => edit(changeProvider(form, p, config))}
                    />
                </div>
            </Field>

            <Field id="model-model" label={t("model.model")} problem={problems.model} hint={lockedHint("model")}>
                <Select
                    id="model-model"
                    aria-label={t("model.model")}
                    items={modelItems}
                    value={form.model}
                    disabled={locked("model")}
                    onValueChange={(m) => edit(changeModel(form, m, config))}
                />
            </Field>

            <Field
                id="model-dim"
                label={t("model.dim")}
                problem={problems.dim}
                hint={lockedHint("dim") ?? (range ? t("model.dimRange", { min: range[0], max: range[1] }) : undefined)}
            >
                <Input id="model-dim" inputMode="numeric" value={form.dim} disabled={locked("dim")} aria-invalid={problems.dim ? true : undefined} onValueChange={set("dim")} />
            </Field>

            <Field id="model-url" label={t("model.baseUrl")} problem={problems.base_url} hint={lockedHint("base_url")}>
                <Input id="model-url" spellCheck={false} value={form.base_url} disabled={locked("base_url")} aria-invalid={problems.base_url ? true : undefined} onValueChange={set("base_url")} />
            </Field>

            <Field id="model-keyenv" label={t("model.keyEnv")} problem={problems.api_key_env} hint={lockedHint("api_key_env")}>
                <Input id="model-keyenv" spellCheck={false} autoCapitalize="characters" value={form.api_key_env} disabled={locked("api_key_env")} aria-invalid={problems.api_key_env ? true : undefined} onValueChange={set("api_key_env")} />
            </Field>

            <Field
                id="model-key"
                label={t("model.key")}
                hint={
                    key === "saved" ? t("model.keySaved")
                    : key === "typed" ? t("model.keyWhere", { path: config.secrets_path })
                    : t("model.keyMissing", { name: form.api_key_env, path: config.secrets_path })
                }
            >
                <Input
                    id="model-key"
                    type="password"
                    autoComplete="off"
                    spellCheck={false}
                    placeholder={key === "saved" ? "••••••••" : undefined}
                    value={apiKey}
                    onValueChange={(v) => { setApiKey(v); setResult((r) => (r?.kind === "saved" ? r : null)); }}
                />
            </Field>

            <div className="flex flex-wrap items-center gap-2">
                <Button className="check-btn" loading={busy === "test"} disabled={invalid || busy !== null} onClick={() => void run("test")}>{t("model.test")}</Button>
                <Button variant="filled" loading={busy === "save"} disabled={invalid || busy !== null} onClick={() => void run("save")}>{t("model.save")}</Button>
            </div>
            <p className="setting-hint text-xs">{t("model.testHint")}</p>

            {result?.kind === "test" && (
                <Note tone={result.reply.ok ? "ok" : "bad"} title={t(result.reply.ok ? "model.testOk" : "model.testFail")}>
                    <pre className="model-lines">{result.reply.lines.join("\n")}</pre>
                </Note>
            )}
            {result?.kind === "failed" && <Note tone="bad">{result.message}</Note>}
            {result?.kind === "saved" && (
                <>
                    <Note tone="ok">{t("model.saved", { model: result.reply.embed.model, dim: result.reply.embed.dim })}</Note>
                    {result.reply.reindex_needed && (
                        <Note tone="warn" title={t("model.reindexTitle")}>
                            <p>{t("model.reindexBody", { model: result.reply.embed.model, dim: result.reply.embed.dim })}</p>
                            <code className="model-code model-cmd">{REINDEX_COMMAND}</code>
                            <p>{t("model.reindexCost")}</p>
                        </Note>
                    )}
                </>
            )}
        </div>
    );
}
