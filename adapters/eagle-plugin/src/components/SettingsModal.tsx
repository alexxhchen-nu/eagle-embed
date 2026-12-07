import { useState } from "react";
import { Button, Input, Modal, Switch } from "glisse";
import { RefreshButton } from "@/components/motion/refresh-button";
import { applyGlassBend, loadGlassBend } from "@/lib/host";
import type { HealthState } from "@/lib/useSearch";

interface Props {
    open: boolean;
    onOpenChange(open: boolean): void;
    base: string;
    health: HealthState;
    onSave(raw: string): string | null;
    onCheck(): Promise<unknown>;
}

export function SettingsModal({ open, onOpenChange, base, health, onSave, onCheck }: Props) {
    const [draft, setDraft] = useState(base);
    const [msg, setMsg] = useState("");
    const [bend, setBend] = useState(loadGlassBend);

    const save = () => setMsg(onSave(draft) ?? "Saved.");

    return (
        <Modal open={open} onOpenChange={onOpenChange} title="Settings" size="sm">
            <Modal.Body>
                <div className="flex flex-col gap-5 p-1">
                    <section className="flex flex-col gap-2">
                        <label htmlFor="serve-base" className="text-xs text-muted-foreground">
                            Search service address (this computer only)
                        </label>
                        <div className="flex gap-2">
                            <Input
                                id="serve-base"
                                aria-label="Search service address"
                                value={draft}
                                onValueChange={setDraft}
                                spellCheck={false}
                                onKeyDown={(e) => { if (e.key === "Enter") save(); }}
                            />
                            <Button variant="filled" onClick={save}>Save</Button>
                        </div>
                        <p role="status" className="min-h-4 text-xs text-muted-foreground">{msg}</p>
                    </section>

                    <section className="flex items-center justify-between gap-3">
                        <div className="min-w-0">
                            <div className="text-sm">Service</div>
                            <div className="truncate text-xs text-muted-foreground" title={health.detail}>{health.detail}</div>
                        </div>
                        <RefreshButton onRefresh={onCheck} labels={{ refresh: "Check", refreshing: "Checking", updated: "Checked" }} />
                    </section>

                    <section className="flex items-center justify-between gap-3">
                        <div>
                            <div className="text-sm">Glass bending</div>
                            <div className="text-xs text-muted-foreground">Turn off if scrolling feels slow. Frost and colour stay.</div>
                        </div>
                        <Switch
                            aria-label="Glass bending"
                            checked={bend}
                            onCheckedChange={(v) => { setBend(v); applyGlassBend(v); }}
                        />
                    </section>
                </div>
            </Modal.Body>
        </Modal>
    );
}
