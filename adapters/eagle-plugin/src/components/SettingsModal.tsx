import { useState } from "react";
import { Button, Input, Modal } from "glisse";
import { OutlineSwitch } from "@/components/OutlineSwitch";
import { RefreshButton } from "@/components/motion/refresh-button";
import { ProgressStatus } from "@/components/ProgressStatus";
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
                <div className="settings-stack settings-scroll">
                    <section className="set-section">
                        <label htmlFor="serve-base" className="set-title">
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
                        {msg && <p role="status" className="setting-hint text-xs">{msg}</p>}
                    </section>

                    <section className="set-section set-row">
                        <div className="min-w-0">
                            <div className="set-title">{t("settings.service")}</div>
                            {health.state === "checking" ? (
                                <ProgressStatus compact label={health.detail} detail={t("status.checkingBase", { base })} />
                            ) : (
                                <div className="setting-hint truncate text-xs" title={health.detail}>{health.detail}</div>
                            )}
                        </div>
                        <RefreshButton className="check-btn" onRefresh={onCheck} labels={{ refresh: t("settings.check"), refreshing: t("settings.checking"), updated: t("settings.checked") }} />
                    </section>

                    <ModelSettings open={open} base={base} onChanged={onCheck} />

                    <section className="set-section set-row">
                        <div>
                            <div className="set-title">{t("settings.glassTitle")}</div>
                            <div className="setting-hint text-xs">{t("settings.glassHint")}</div>
                        </div>
                        <div className="flex items-center gap-2">
                            <span className="switch-state" data-on={bend || undefined}>{t(bend ? "settings.on" : "settings.off")}</span>
                            <OutlineSwitch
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
