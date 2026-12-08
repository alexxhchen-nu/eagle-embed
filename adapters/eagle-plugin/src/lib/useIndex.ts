import { useCallback, useEffect, useRef, useState } from "react";
import * as API from "./api.ts";
import type { IndexProblem } from "./indexNotice.ts";
import { serveToken } from "./useSettings.ts";

/** How often the status is read while, and only while, a run the user started is going. */
export const POLL_MS = 1500;

const doFetch: API.FetchFn = (url, init) => fetch(url, init);

/** A run another window started, or one this service still has: counts follow with the first status read. */
const JUST_STARTED: API.IndexStatus = {
    state: "running", total: 0, todo: 0, embedded: 0, failed: 0, removed: 0, reason: null, error: null, finished_at: null,
};

function problemOf(outcome: API.Outcome<unknown>): IndexProblem {
    if (outcome.status === 401) return { kind: "auth" };
    if (outcome.message === "unreachable") return { kind: "unreachable" };
    if (API.conflictState(outcome) === "busy") return { kind: "busy" };
    return { kind: "other", message: outcome.message };
}

interface Options {
    base: string;
    /** Called once a run ends, whether it finished or failed, so the indexed count in the health chip follows. */
    onFinished(): Promise<unknown>;
}

/** What the index run exposes to the window. */
export interface IndexControl {
    status: API.IndexStatus | null;
    problem: IndexProblem | null;
    /** The start request is in flight. */
    starting: boolean;
    /** A start is in flight or a run is going; the button is unavailable. */
    running: boolean;
    start(): Promise<void>;
    /** Hides the result of a finished run, or the explanation of a refused start. A run in progress cannot be dismissed. */
    dismiss(): void;
}

/** The manual "index new images" run: POST /index to start it, GET /index/status every POLL_MS while it runs. Idle means no requests at all. */
export function useIndex({ base, onFinished }: Options): IndexControl {
    const [status, setStatus] = useState<API.IndexStatus | null>(null);
    const [problem, setProblem] = useState<IndexProblem | null>(null);
    const [starting, setStarting] = useState(false);

    const baseRef = useRef(base);
    baseRef.current = base;
    const finishedRef = useRef(onFinished);
    finishedRef.current = onFinished;
    const startingRef = useRef(false);

    const polling = status?.state === "running";
    const running = starting || polling;

    // A run may already go (started from another window, or before this one opened). Pick it up once; this is not a poll.
    useEffect(() => {
        let live = true;
        void API.getIndexStatus(doFetch, base, serveToken()).then((r) => {
            if (live && r.ok && r.body?.state === "running") setStatus(r.body);
        });
        return () => {
            live = false;
        };
    }, [base]);

    useEffect(() => {
        if (!polling) return;
        let live = true;
        let timer = 0;
        const tick = async () => {
            const r = await API.getIndexStatus(doFetch, baseRef.current, serveToken());
            if (!live) return;
            if (!r.ok || !r.body) {
                setStatus(null);
                setProblem(problemOf(r));
                return;
            }
            setStatus(r.body);
            if (r.body.state === "running") timer = window.setTimeout(tick, POLL_MS);
            else void finishedRef.current();
        };
        timer = window.setTimeout(tick, POLL_MS);
        return () => {
            live = false;
            window.clearTimeout(timer);
        };
    }, [polling, base]);

    const start = useCallback(async () => {
        if (startingRef.current) return;
        startingRef.current = true;
        setStarting(true);
        setProblem(null);
        setStatus(null);
        try {
            const r = await API.startIndex(doFetch, baseRef.current, serveToken());
            if (r.ok && r.body) setStatus(r.body as API.IndexStatus);
            else if (API.conflictState(r) === "running") setStatus(JUST_STARTED);
            else setProblem(problemOf(r));
        } finally {
            startingRef.current = false;
            setStarting(false);
        }
    }, []);

    /** Hides the result of a finished run, or the explanation of a refused start. A run in progress cannot be dismissed. */
    const dismiss = useCallback(() => {
        setProblem(null);
        setStatus((s) => (s?.state === "running" ? s : null));
    }, []);

    return { status, problem, starting, running, start, dismiss };
}
