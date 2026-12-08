import type { IndexStatus } from "./api.ts";
import { TOKEN_PATH_HINT } from "./host.ts";
import { t } from "./translate.ts";

/** Why a start or a status read did not give a run to show. */
export type IndexProblem =
    | { kind: "busy" }
    | { kind: "auth" }
    | { kind: "unreachable" }
    | { kind: "other"; message: string };

export type NoticeTone = "run" | "ok" | "warn" | "bad";

export interface Notice {
    tone: NoticeTone;
    /** The headline the user reads. */
    text: string;
    /** A second, quieter line. */
    detail?: string;
    /** What a screen reader hears. Differs from `text` only while running, so each poll does not interrupt it. */
    speak: string;
    /** 0..1 while the total is known, null while the run is still reading the library; absent when nothing is running. */
    progress?: number | null;
}

function fromProblem(p: IndexProblem, base: string): Notice {
    const text =
        p.kind === "busy" ? t("index.busy")
        : p.kind === "auth" ? t("model.tokenWrong", { path: TOKEN_PATH_HINT })
        : p.kind === "unreachable" ? t("error.unreachable", { base })
        : p.message;
    return { tone: p.kind === "busy" ? "warn" : "bad", text, speak: text };
}

function fromStatus(s: IndexStatus): Notice | null {
    if (s.state === "running") {
        const reading = s.todo <= 0;
        return {
            tone: "run",
            text: reading ? t("index.reading") : t("index.progress", { done: s.embedded, todo: s.todo }),
            speak: t("index.started"),
            progress: reading ? null : Math.min(1, s.embedded / s.todo),
        };
    }
    if (s.state === "done") {
        const text = s.embedded <= 0 ? t("index.nothing") : t(s.embedded === 1 ? "index.doneOne" : "index.done", { n: s.embedded });
        const unread = s.failed > 0 ? t("index.unread", { n: s.failed }) : undefined;
        return { tone: unread ? "warn" : "ok", text, detail: unread, speak: unread ? `${text}. ${unread}` : text };
    }
    if (s.state === "failed") {
        const text = t(s.reason === "eagle" ? "index.failEagle" : s.reason === "embedder" ? "index.failEmbedder" : "index.failOther");
        const detail = s.reason !== "eagle" && s.reason !== "embedder" && s.error ? s.error : undefined;
        return { tone: "bad", text, detail, speak: text };
    }
    if (s.state === "busy") return fromProblem({ kind: "busy" }, "");
    return null;
}

/** What to tell the user now, or null for nothing. A problem wins over an older status; a start in flight reads as a run that has not reported yet. */
export function indexNotice(status: IndexStatus | null, problem: IndexProblem | null, starting: boolean, base: string): Notice | null {
    if (problem) return fromProblem(problem, base);
    if (status) return fromStatus(status);
    if (starting) return { tone: "run", text: t("index.reading"), speak: t("index.started"), progress: null };
    return null;
}
