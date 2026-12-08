import { useCallback, useEffect, useRef, useState } from "react";
import * as API from "./api.ts";
import { readServeToken, TOKEN_PATH_HINT } from "./host.ts";
import { t } from "./translate.ts";

const MODE_KEY = "eagleEmbed.modelMode";
const TOKEN_KEY = "eagleEmbed.serveToken";

/** The access token for the token-protected routes: one typed in Settings wins, else the token file. Read on every call, since `serve` may have created the file since. */
export function serveToken(): string {
    return API.cleanToken(localStorage.getItem(TOKEN_KEY)) || readServeToken();
}

/** Where the embedding model is set: the config file (read-only here) or the form in this window. */
export type Mode = "file" | "plugin";

export type ActionResult<T> = { ok: true; body: T } | { ok: false; message: string };

const doFetch: API.FetchFn = (url, init) => fetch(url, init);

function loadMode(): Mode {
    return localStorage.getItem(MODE_KEY) === "plugin" ? "plugin" : "file";
}

/** Our own wording for the failures the user can fix; every other message comes from the service. */
function explain(outcome: API.Outcome, base: string): string {
    if (outcome.status === 401) return t("model.tokenWrong", { path: TOKEN_PATH_HINT });
    if (outcome.message === "unreachable") return t("error.unreachable", { base });
    return API.explain(outcome, base);
}

interface Options {
    base: string;
    /** The settings are read whenever this turns true, and again when the address changes. */
    open: boolean;
    /** Called after the service changed its model, so the health badge can follow. */
    onChanged(): Promise<unknown>;
}

/** The service's embedding-model settings (GET/PUT /config) and the access token those routes need. */
export function useModelSettings({ base, open, onChanged }: Options) {
    const [mode, setModeState] = useState<Mode>(loadMode);
    const [manualToken, setManualToken] = useState(() => API.cleanToken(localStorage.getItem(TOKEN_KEY)));
    const [fileToken, setFileToken] = useState(() => readServeToken() !== "");
    const [authFailed, setAuthFailed] = useState(false);
    const [config, setConfig] = useState<API.ConfigReply | null>(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    const seq = useRef(0);
    const baseRef = useRef(base);
    baseRef.current = base;
    const manualRef = useRef(manualToken);
    manualRef.current = manualToken;
    const changedRef = useRef(onChanged);
    changedRef.current = onChanged;

    /** A token typed by the user wins; else the one in the token file (read each time: `serve` may have created it since). */
    const token = () => manualRef.current || readServeToken();

    const track = <T,>(r: API.Outcome<T>): API.Outcome<T> => {
        if (r.status === 401) setAuthFailed(true);
        else if (r.ok) setAuthFailed(false);
        return r;
    };

    const adopt = (next: API.ConfigReply) => {
        setConfig(next);
        setError("");
    };

    const load = useCallback(async () => {
        const mine = ++seq.current;
        setLoading(true);
        setFileToken(readServeToken() !== "");
        const r = track(await API.getConfig(doFetch, baseRef.current, token()));
        if (mine !== seq.current) return;
        setLoading(false);
        if (r.ok && r.body) adopt(r.body);
        else {
            setConfig(null);
            setError(explain(r, baseRef.current));
        }
    }, []);

    useEffect(() => {
        if (open) void load();
    }, [open, base, load]);

    /** Re-reads config.toml and the environment (for people who edited the file by hand). */
    const reload = async (): Promise<ActionResult<API.ConfigReply>> => {
        const r = track(await API.reloadConfig(doFetch, baseRef.current, token()));
        if (!r.ok || !r.body) return { ok: false, message: explain(r, baseRef.current) };
        adopt(r.body);
        await changedRef.current();
        return { ok: true, body: r.body };
    };

    /** Tries the settings with 3 embeddings. Nothing is saved, whatever the answer. */
    const test = async (embed: API.EmbedSettings, apiKey: string): Promise<ActionResult<API.TestReply>> => {
        const r = track(await API.testConfig(doFetch, baseRef.current, token(), embed, apiKey));
        return r.ok && r.body ? { ok: true, body: r.body } : { ok: false, message: explain(r, baseRef.current) };
    };

    const save = async (embed: API.EmbedSettings, apiKey: string): Promise<ActionResult<API.SaveReply>> => {
        const r = track(await API.saveConfig(doFetch, baseRef.current, token(), embed, apiKey));
        if (!r.ok || !r.body) return { ok: false, message: explain(r, baseRef.current) };
        adopt(r.body);
        await changedRef.current();
        return { ok: true, body: r.body };
    };

    const setMode = (next: Mode) => {
        localStorage.setItem(MODE_KEY, next);
        setModeState(next);
    };

    const setToken = (raw: string) => {
        const clean = API.cleanToken(raw);
        localStorage.setItem(TOKEN_KEY, clean);
        manualRef.current = clean;
        setManualToken(clean);
    };

    return { mode, setMode, config, loading, error, load, reload, test, save, token: manualToken, setToken, showToken: authFailed || !fileToken };
}
