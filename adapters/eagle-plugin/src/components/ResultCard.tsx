import { motion } from "motion/react";
import { percent, type JoinedHit } from "@/lib/api";
import { icon } from "@/components/icons";
import { t } from "@/lib/translate";
import { cn } from "@/lib/utils";

interface Props {
    hit: JoinedHit;
    index: number;
    selected: boolean;
    onPick(id: string): void;
    onSimilar(id: string, name: string): void;
}

export function ResultCard({ hit, index, selected, onPick, onSimilar }: Props) {
    return (
        <motion.div
            role="listitem"
            data-id={hit.id}
            initial={{ opacity: 0, y: 10, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ type: "spring", stiffness: 380, damping: 32, delay: Math.min(index, 12) * 0.02 }}
            data-selected={selected || undefined}
            className={cn(
                "card group relative overflow-hidden rounded-2xl border-2 bg-card transition-colors",
                selected ? "border-(--accent-ring)" : "border-transparent hover:border-(--accent-ring)/60",
            )}
        >
            <button
                type="button"
                className="flex w-full cursor-pointer flex-col text-left"
                aria-label={t(selected ? "card.deselect" : "card.select", { name: hit.name })}
                aria-pressed={selected}
                onClick={() => onPick(hit.id)}
            >
                <img
                    className="block aspect-square w-full bg-border-strong object-cover"
                    src={hit.thumbnailURL}
                    alt=""
                    loading="lazy"
                    draggable={false}
                    decoding="async"
                />
                <span className="block min-w-0 px-2.5 pt-1.5 pb-2">
                    <span className="block truncate text-xs" title={hit.name}>{hit.name}</span>
                    <span className="meta-text block text-[11px]">{t("card.similar", { pct: percent(hit.score) })}</span>
                </span>
            </button>
            {selected && <span className="card-check" aria-hidden="true">{icon("check")}</span>}
            {/* A plain button, not Glisse glass: 24+ live glass surfaces (blur and refraction) over a scrolling grid made it stutter. */}
            <button
                type="button"
                className="card-similar"
                aria-label={t("card.findMore", { name: hit.name })}
                title={t("card.findMore", { name: hit.name })}
                onClick={() => onSimilar(hit.id, hit.name)}
            >
                {icon("similar")}
            </button>
        </motion.div>
    );
}
