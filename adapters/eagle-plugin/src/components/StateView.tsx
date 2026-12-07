import { TextReveal } from "@/components/motion/text-reveal";
import { TextShimmer } from "@/components/motion/text-shimmer";
import { RadarCircle } from "@/components/ui/radar-circle/radar-circle";
import { SparkleCircle } from "@/components/ui/sparkle-circle/sparkle-circle";
import { CrossCircle } from "@/components/ui/cross-circle/cross-circle";
import { t } from "@/lib/translate";
import type { View } from "@/lib/useSearch";

const ACCENT = "var(--accent-ring)";
const BAD = "var(--danger)";

/** What fills the window when there are no results: the invitation, the wait, or the reason nothing came back. */
export function StateView({ view }: { view: Exclude<View, { kind: "results" }> }) {
    return (
        <div className="flex min-h-[55vh] flex-col items-center justify-center gap-5 px-6 text-center">
            {view.kind === "idle" && (
                <>
                    <SparkleCircle size={88} color={ACCENT} aria-label={t("manifest.app.name")} />
                    <div className="flex flex-col gap-1.5">
                        <TextReveal as="h1" text={t("idle.title")} className="text-2xl font-semibold tracking-tight" />
                        <TextReveal text={t("idle.hint")} delay={0.5} stagger={0.03} blur={6} className="text-sm text-muted-foreground" />
                    </div>
                </>
            )}
            {view.kind === "loading" && (
                <>
                    <RadarCircle size={72} color={ACCENT} aria-label={t("loading.label")} />
                    <TextShimmer className="text-sm">{t("loading.label")}</TextShimmer>
                </>
            )}
            {view.kind === "empty" && <p className="whitespace-pre-wrap text-sm text-muted-foreground">{view.message}</p>}
            {view.kind === "error" && (
                <>
                    <CrossCircle size={64} color={BAD} aria-label={t("error.problem")} />
                    <p role="alert" className="max-w-md whitespace-pre-wrap text-sm text-(--danger)">{view.message}</p>
                </>
            )}
        </div>
    );
}
