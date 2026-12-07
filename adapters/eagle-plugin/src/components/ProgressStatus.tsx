import { useEffect, useState } from "react";
import { t } from "@/lib/translate";

/** Seconds before the wait counter appears, and before we admit the wait is longer than usual. */
const SHOW_ELAPSED_AFTER = 2;
const SLOW_AFTER = 8;

interface Props {
    /** What is happening, in a few words ("Loading the model settings…"). */
    label: string;
    /** The concrete step or target ("Connecting to http://127.0.0.1:8737 and reading /config"). */
    detail?: string;
    /** Smaller, left-aligned: for use inside a settings row. */
    compact?: boolean;
    className?: string;
}

/**
 * A wait the user can read: a moving bar, what is being done, where, and how long it has taken.
 * The bar is indeterminate on purpose: the service reports no progress, and a fake percentage would be a lie.
 * The elapsed counter is the honest progress signal, and past SLOW_AFTER it says the wait is longer than usual.
 */
export function ProgressStatus({ label, detail, compact, className }: Props) {
    const [seconds, setSeconds] = useState(0);

    useEffect(() => {
        const started = Date.now();
        const id = window.setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
        return () => window.clearInterval(id);
    }, []);

    const note =
        seconds >= SLOW_AFTER
            ? `${t("progress.elapsed", { s: seconds })} · ${t("progress.slow")}`
            : seconds >= SHOW_ELAPSED_AFTER
              ? t("progress.elapsed", { s: seconds })
              : "";

    return (
        <div className={`progress-status${compact ? " progress-compact" : ""}${className ? ` ${className}` : ""}`} aria-busy="true">
            <div role="progressbar" aria-label={label} aria-valuetext={detail ?? label} className="progress-track">
                <div className="progress-fill" />
            </div>
            <div className="progress-label">{label}</div>
            {detail && <div className="progress-detail">{detail}</div>}
            {note && (
                <div role="status" className="progress-note" data-slow={seconds >= SLOW_AFTER || undefined}>
                    {note}
                </div>
            )}
        </div>
    );
}
