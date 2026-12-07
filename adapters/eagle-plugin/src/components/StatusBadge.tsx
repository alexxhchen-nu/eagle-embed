import { AnimatedBadge, type AnimatedBadgeStatus } from "@/components/motion/animated-badge";
import { Tooltip } from "@/components/motion/tooltip";
import { t } from "@/lib/translate";
import type { HealthState } from "@/lib/useSearch";

const STATUS: Record<HealthState["state"], AnimatedBadgeStatus> = {
    checking: "loading",
    ok: "success",
    empty: "warning",
    down: "danger",
};

function label(h: HealthState): string {
    if (h.state === "ok") return t("status.ok", { n: h.vectors ?? 0 });
    return t(`status.${h.state}`);
}

/** The search service's health, small enough to sit inside the search field. The text hides on narrow windows. */
export function StatusBadge({ health }: { health: HealthState }) {
    return (
        <Tooltip content={health.detail} side="bottom" align="end">
            <AnimatedBadge
                status={STATUS[health.state]}
                size="sm"
                aria-live="polite"
                tabIndex={0}
                className="border-transparent bg-transparent px-1.5"
            >
                <span className="max-sm:hidden">{label(health)}</span>
            </AnimatedBadge>
        </Tooltip>
    );
}
