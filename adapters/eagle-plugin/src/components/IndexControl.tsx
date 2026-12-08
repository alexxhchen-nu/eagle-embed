import { Tooltip } from "@/components/motion/tooltip";
import { icon } from "@/components/icons";
import { indexNotice } from "@/lib/indexNotice";
import { t } from "@/lib/translate";
import type { IndexControl } from "@/lib/useIndex";

/**
 * "Index new images", a quiet button that sits inside the search field right beside the indexed-count chip.
 * While a run goes it stays in place, dimmed and spinning (aria-disabled, not disabled, so keyboard focus is not lost mid-run).
 * The label hides on narrow windows, like the chip's, and the tooltip carries it.
 */
export function IndexButton({ index }: { index: IndexControl }) {
    const label = t("index.button");
    return (
        <Tooltip content={label} side="bottom" align="end">
            <button
                type="button"
                className="index-btn"
                aria-label={label}
                aria-disabled={index.running}
                aria-busy={index.running}
                onClick={() => {
                    if (!index.running) void index.start();
                }}
            >
                {icon(index.running ? "refresh" : "database")}
                <span className="max-sm:hidden">{label}</span>
            </button>
        </Tooltip>
    );
}

/**
 * What the run is doing and how it ended. It floats under the top bar, so appearing or changing never moves anything.
 * The screen reader hears the sr-only copy in a live region that is always mounted (a region added together with its text is often missed).
 */
export function IndexNotice({ index, base }: { index: IndexControl; base: string }) {
    const notice = indexNotice(index.status, index.problem, index.starting, base);
    const bar = notice?.tone === "run" ? notice.progress : undefined;
    return (
        <div className="index-notice-slot">
            <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
                {notice?.speak}
            </div>
            {notice && (
                <div className="index-notice" data-tone={notice.tone}>
                    <div className="index-body" aria-hidden="true">
                        <span>{notice.text}</span>
                        {notice.detail && <span className="index-detail">{notice.detail}</span>}
                        {bar !== undefined && (
                            <div className="index-bar" data-indeterminate={bar === null || undefined}>
                                <div className="index-bar-fill" style={bar === null ? undefined : { width: `${Math.round(bar * 100)}%` }} />
                            </div>
                        )}
                    </div>
                    {notice.tone !== "run" && (
                        <button type="button" className="index-dismiss" aria-label={t("index.dismiss")} onClick={index.dismiss}>
                            {icon("close")}
                        </button>
                    )}
                </div>
            )}
        </div>
    );
}
