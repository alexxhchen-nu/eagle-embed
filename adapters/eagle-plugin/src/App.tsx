import { useEffect, useMemo, useRef, useState } from "react";
import { Button, ScrollArea, SearchField } from "glisse";
import { debounce } from "@/lib/api";
import { t } from "@/lib/translate";
import { useCalmGlassWhileScrolling } from "@/lib/useCalmGlass";
import { useSearch } from "@/lib/useSearch";
import { useIndex } from "@/lib/useIndex";
import { icon } from "@/components/icons";
import { IndexButton, IndexNotice } from "@/components/IndexControl";
import { ResultCard } from "@/components/ResultCard";
import { SettingsModal } from "@/components/SettingsModal";
import { StateView } from "@/components/StateView";
import { StatusBadge } from "@/components/StatusBadge";

/** Depth of the bar over the scroll area: a 28px control and 8px above and below. */
const BAR = 44;

export default function App() {
    const s = useSearch();
    const index = useIndex({ base: s.base, onFinished: s.checkHealth });
    const [q, setQ] = useState("");
    const [settings, setSettings] = useState(false);
    const root = useRef<HTMLDivElement>(null);
    useCalmGlassWhileScrolling(root);

    const live = useMemo(() => debounce((text: string) => void s.search(text), 450), [s.search]);
    useEffect(() => () => live.cancel(), [live]);

    const focusSearch = () => root.current?.querySelector<HTMLInputElement>("input")?.focus();
    useEffect(() => {
        focusSearch();
        const onShow = () => { focusSearch(); void s.checkHealth(); };
        window.addEventListener("plugin-show", onShow);
        return () => window.removeEventListener("plugin-show", onShow);
    }, [s.checkHealth]);

    const results = s.view.kind === "results" ? s.view : null;
    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key === "Escape" && !settings) { e.preventDefault(); void s.clearSelection(); }
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [s.clearSelection, settings]);

    const allSelected = results !== null && results.hits.length > 0 && results.hits.every((h) => s.selected.includes(h.id));
    const clear = () => { setQ(""); live.cancel(); focusSearch(); };

    return (
        <div ref={root} className="relative h-screen overflow-hidden">
            <div aria-hidden="true" data-glisse-backdrop="" className="aurora absolute inset-0" />

            <div className="absolute inset-0">
                <ScrollArea bar={BAR} style={{ height: "100%" }}>
                    <div className="px-3 pb-5">
                        {results ? (
                            <>
                                <div className="mb-2 flex items-center gap-2">
                                    <span className="meta-text min-w-0 flex-1 truncate text-xs" title={results.title}>
                                        {results.title}{s.selected.length > 0 && <b className="selected-count">{t("results.selectedCount", { n: s.selected.length })}</b>}
                                    </span>
                                    {/* Always enabled: Eagle may hold a selection the plugin did not make (you clicked in the library). */}
                                    <Button size="sm" icon={icon("close")} aria-label={t("results.clearSelection")} onClick={() => void s.clearSelection()}>
                                        <span className="max-sm:hidden">{t("results.clearSelection")}</span>
                                    </Button>
                                    <Button
                                        size="sm"
                                        icon={icon("select-all")}
                                        aria-label={t("results.selectAll")}
                                        disabled={allSelected}
                                        onClick={() => void s.select(results.hits.map((h) => h.id))}
                                    >
                                        <span className="max-sm:hidden">{t("results.selectAll")}</span>
                                    </Button>
                                </div>
                                <div role="list" className="result-grid">
                                    {results.hits.map((hit, i) => (
                                        <ResultCard
                                            key={hit.id}
                                            hit={hit}
                                            index={i}
                                            selected={s.selected.includes(hit.id)}
                                            onPick={(id) => void s.toggle(id)}
                                            onSimilar={(id, name) => void s.like(id, name)}
                                        />
                                    ))}
                                </div>
                            </>
                        ) : (
                            <StateView view={s.view as Exclude<typeof s.view, { kind: "results" }>} />
                        )}
                    </div>
                </ScrollArea>
            </div>

            <div className="absolute inset-x-0 top-0 z-10 flex items-center gap-2 px-3 py-2">
                {s.previous && (
                    <Button
                        size="sm"
                        icon={icon("back")}
                        aria-label={t("back")}
                        onClick={() => { setQ(s.previous!.q); void s.search(s.previous!.q); }}
                    />
                )}
                <form
                    className="search-form min-w-0 flex-1"
                    onSubmit={(e) => { e.preventDefault(); live.cancel(); void s.search(q); }}
                >
                    <SearchField
                        size="sm"
                        aria-label={t("search.label")}
                        placeholder={t("search.placeholder")}
                        value={q}
                        onValueChange={(v) => { setQ(v); if (v.trim().length >= 2) live(v); }}
                        clearable={false}
                        trailing={
                            <span className="flex items-center gap-0.5">
                                {q && (
                                    <button type="button" aria-label={t("search.clear")} className="field-clear" onClick={clear}>
                                        {icon("close")}
                                    </button>
                                )}
                                <IndexButton index={index} />
                                <StatusBadge health={s.health} />
                            </span>
                        }
                        spellCheck={false}
                    />
                </form>
                <Button size="sm" icon={icon("settings")} aria-label={t("settings.open")} onClick={() => setSettings(true)} />
            </div>

            <IndexNotice index={index} base={s.base} />

            <SettingsModal
                open={settings}
                onOpenChange={setSettings}
                base={s.base}
                health={s.health}
                onSave={s.saveBase}
                onCheck={s.checkHealth}
            />
        </div>
    );
}
