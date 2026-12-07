import { AnimatedBadge, type AnimatedBadgeStatus } from "@/components/motion/animated-badge";
import { Tooltip } from "@/components/motion/tooltip";
import type { HealthState } from "@/lib/useSearch";

const MAP: Record<HealthState["state"], { status: AnimatedBadgeStatus; label: (h: HealthState) => string }> = {
    checking: { status: "loading", label: () => "Checking" },
    ok: { status: "success", label: (h) => `${"vectors" in h ? h.vectors : 0} indexed` },
    empty: { status: "warning", label: () => "Not indexed" },
    down: { status: "danger", label: () => "Offline" },
};

/** The search service's health: one badge, with the model and the full message in a tooltip. */
export function StatusBadge({ health }: { health: HealthState }) {
    const m = MAP[health.state];
    return (
        <Tooltip content={health.detail} side="bottom" align="end">
            <AnimatedBadge status={m.status} size="sm" aria-live="polite" tabIndex={0}>
                {m.label(health)}
            </AnimatedBadge>
        </Tooltip>
    );
}
