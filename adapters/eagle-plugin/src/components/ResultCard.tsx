import { motion } from "motion/react";
import { Button } from "glisse";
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
            className={cn(
                "group relative overflow-hidden rounded-2xl border-2 bg-card transition-colors",
                selected ? "border-(--accent-ring) bg-(--accent-ring)/15" : "border-transparent hover:border-(--accent-ring)/60",
            )}
        >
            <button
                type="button"
                className="flex w-full cursor-pointer flex-col text-left"
                aria-label={t("card.select", { name: hit.name })}
                onClick={() => onPick(hit.id)}
            >
                <img
                    className="block aspect-square w-full bg-border-strong object-cover"
                    src={hit.thumbnailURL}
                    alt=""
                    loading="lazy"
                    draggable={false}
                />
                <span className="block min-w-0 px-2.5 pt-1.5 pb-2">
                    <span className="block truncate text-xs" title={hit.name}>{hit.name}</span>
                    <span className="block text-[11px] text-muted-foreground">{t("card.similar", { pct: percent(hit.score) })}</span>
                </span>
            </button>
            <div className="absolute top-2 right-2 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
                <Button
                    size="sm"
                    icon={icon("similar")}
                    aria-label={t("card.findMore", { name: hit.name })}
                    onClick={() => onSimilar(hit.id, hit.name)}
                />
            </div>
        </motion.div>
    );
}
