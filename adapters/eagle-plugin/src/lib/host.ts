import type { EagleItem } from "./api.ts";

/** Thin wrapper over Eagle's plugin API, so the rest of the app also runs in a plain browser (dev, tests). */
export const inEagle = (): boolean => typeof eagle !== "undefined";

export function log(level: "info" | "warn" | "error", message: string): void {
    try {
        eagle?.log[level](message);
    } catch {
        /* not inside Eagle */
    }
}

export async function selectItems(ids: string[]): Promise<void> {
    if (typeof eagle === "undefined") throw new Error("not inside Eagle");
    await eagle.item.select(ids);
}

export async function getItems(ids: string[]): Promise<EagleItem[]> {
    if (typeof eagle === "undefined") return [];
    return eagle.item.getByIds(ids);
}

export function applyTheme(theme: unknown): void {
    const t = String(theme ?? "").toLowerCase();
    const dark =
        t === "dark" || t === "gray" || t === "purple" || t === "blue" ||
        (t === "auto" && window.matchMedia?.("(prefers-color-scheme: dark)").matches);
    const root = document.documentElement;
    root.dataset.theme = dark ? "dark" : "light"; // Glisse
    root.classList.toggle("dark", dark); // beUI
}

/** Glass bending is the costly part of Glisse in Chromium; this switch turns it off app-wide (see docs). */
const BEND_KEY = "eagleEmbed.glassBend";

export function loadGlassBend(): boolean {
    return localStorage.getItem(BEND_KEY) !== "off";
}

export function applyGlassBend(on: boolean): void {
    localStorage.setItem(BEND_KEY, on ? "on" : "off");
    document.documentElement.dataset.glisseRefraction = on ? "on" : "off";
}

/** Where `serve` keeps its access token (docs/DESIGN.md section 4). Shown to the user; the plugin builds the real path with Node. */
export const TOKEN_PATH_HINT = "~/.config/eagle-embed/serve.token";

interface NodeRequire {
    (id: "fs"): { readFileSync(path: string, encoding: "utf8"): string };
    (id: "os"): { homedir(): string };
    (id: "path"): { join(...parts: string[]): string };
}

/** The access token read straight from the token file. Only works inside Eagle, whose plugin windows have Node; "" anywhere else or when the file is missing. */
export function readServeToken(): string {
    try {
        const g: object = globalThis;
        if (!("require" in g) || typeof g.require !== "function") return "";
        const req = g.require as NodeRequire; // Electron's own `require`, checked above to be a function
        const file = req("path").join(req("os").homedir(), ".config", "eagle-embed", "serve.token");
        return req("fs").readFileSync(file, "utf8").trim();
    } catch {
        return "";
    }
}
