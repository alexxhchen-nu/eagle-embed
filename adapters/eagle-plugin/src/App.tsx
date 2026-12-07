import { useEffect, useMemo, useRef, useState } from "react";
import { Button, ScrollArea, SearchField, Toolbar } from "glisse";
import { debounce } from "@/lib/api";
import { useSearch } from "@/lib/useSearch";
import { icon } from "@/components/icons";
import { ResultCard } from "@/components/ResultCard";
import { SettingsModal } from "@/components/SettingsModal";
import { StateView } from "@/components/StateView";
import { StatusBadge } from "@/components/StatusBadge";

const BAR = 72;

export default function App() {
    const s = useSearch();
    const [q, setQ] = useState("");
    const [settings, setSettings] = useState(false);
    const root = useRef<HTMLDivElement>(null);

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

    return (
        <div ref={root} className="relative h-screen overflow-hidden">
            <div aria-hidden="true" data-glisse-backdrop="" className="aurora absolute inset-0" />

            <div className="absolute inset-0">
            <ScrollArea bar={BAR} style={{ height: "100%" }}>
                <div className="px-4 pb-6">
                    {results ? (
                        <>
                            <div className="mb-3 flex items-center gap-3">
                                <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground" title={results.title}>
                                    {results.title}
                                </span>
                                <Button
                                    size="sm"
                                    icon={icon("select-all")}
                                    onClick={() => void s.select(results.hits.map((h) => h.id))}
                                >
                                    Select all in Eagle
                                </Button>
                            </div>
                            <div role="list" className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-3">
                                {results.hits.map((hit, i) => (
                                    <ResultCard
                                        key={hit.id}
                                        hit={hit}
                                        index={i}
                                        selected={s.selected.includes(hit.id)}
                                        onPick={(id) => void s.select([id])}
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

            <div className="absolute inset-x-0 top-0 z-10 p-3">
                <Toolbar
                    aria-label="Semantic search"
                    items={[
                        ...(s.previous
                            ? [[{ label: "Back to previous search", icon: icon("back"), onSelect: () => { setQ(s.previous!.q); void s.search(s.previous!.q); } }]]
                            : []),
                        <form
                            key="search"
                            className="search-form"
                            onSubmit={(e) => { e.preventDefault(); live.cancel(); void s.search(q); }}
                        >
                            <SearchField
                                aria-label="Search the library by description"
                                placeholder="Describe the image you want, in any language"
                                value={q}
                                onValueChange={(v) => { setQ(v); if (v.trim().length >= 2) live(v); }}
                                spellCheck={false}
                            />
                        </form>,
                        <StatusBadge key="status" health={s.health} />,
                        [{ label: "Settings", icon: icon("settings"), onSelect: () => setSettings(true) }],
                    ]}
                />
            </div>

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
