import { useState } from "react";
import { Button, Input, Modal, Switch } from "glisse";
import { RefreshButton } from "@/components/motion/refresh-button";
import { ModelSettings } from "@/components/ModelSettings";
import { applyGlassBend, loadGlassBend } from "@/lib/host";
import { t } from "@/lib/translate";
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

    const save = () => setMsg(onSave(draft) ?? t("settings.saved"));

    return (
        <Modal open={open} onOpenChange={onOpenChange} title={t("settings.title")} size="sm">
            <Modal.Body>
                <div className="flex flex-col gap-5 p-1">
                    <section className="flex flex-col gap-2">
                        <label htmlFor="serve-base" className="text-xs text-muted-foreground">
                            {t("settings.addressLabel")}
                        </label>
                        <div className="flex gap-2">
                            <Input
                                id="serve-base"
                                aria-label={t("settings.address")}
                                value={draft}
                                onValueChange={setDraft}
                                spellCheck={false}
                                onKeyDown={(e) => { if (e.key === "Enter") save(); }}
                            />
                            <Button variant="filled" onClick={save}>{t("settings.save")}</Button>
                        </div>
                        <p role="status" className="min-h-4 text-xs text-muted-foreground">{msg}</p>
                    </section>

                    <section className="flex items-center justify-between gap-3">
                        <div className="min-w-0">
                            <div className="text-sm">{t("settings.service")}</div>
                            <div className="setting-hint truncate text-xs" title={health.detail}>{health.detail}</div>
                        </div>
                        <RefreshButton className="check-btn" onRefresh={onCheck} labels={{ refresh: t("settings.check"), refreshing: t("settings.checking"), updated: t("settings.checked") }} />
                    </section>

                    <ModelSettings open={open} base={base} onChanged={onCheck} />

                    <section className="flex items-center justify-between gap-3">
                        <div>
                            <div className="text-sm">{t("settings.glassTitle")}</div>
                            <div className="setting-hint text-xs">{t("settings.glassHint")}</div>
                        </div>
                        <div className="flex items-center gap-2">
                            <span className="switch-state" data-on={bend || undefined}>{t(bend ? "settings.on" : "settings.off")}</span>
                            <Switch
                                aria-label={t("settings.glassTitle")}
                                checked={bend}
                                onCheckedChange={(v) => { setBend(v); applyGlassBend(v); }}
                            />
                        </div>
                    </section>
                </div>
            </Modal.Body>
        </Modal>
    );
}
