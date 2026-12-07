import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";
import { TooltipProvider } from "@/components/motion/tooltip";
import { applyGlassBend, applyTheme, loadGlassBend } from "@/lib/host";
import { resolveLocale, setLocale, t } from "@/lib/translate";

/** Eagle's interface language when inside Eagle, else the system language. */
function applyLocale(raw: unknown) {
    const locale = resolveLocale(raw);
    setLocale(locale);
    document.documentElement.lang = locale.replace("_", "-");
    document.title = t("manifest.app.name");
}

function mount() {
    createRoot(document.getElementById("root")!).render(
        <StrictMode>
            <TooltipProvider>
                <App />
            </TooltipProvider>
        </StrictMode>,
    );
}

applyGlassBend(loadGlassBend());

if (typeof eagle !== "undefined") {
    eagle.onPluginCreate(() => {
        applyLocale(eagle!.app?.locale ?? navigator.language);
        // Eagle restores the size you last left the window at, which overrides manifest.json (window-state.json). Open at the designed size.
        void eagle!.window.setSize(920, 620).catch(() => {});
        try { applyTheme(eagle!.app?.theme); } catch { applyTheme("auto"); }
        mount();
    });
    eagle.onPluginShow(() => window.dispatchEvent(new Event("plugin-show")));
    eagle.onThemeChanged(applyTheme);
} else {
    applyLocale(navigator.language);
    applyTheme("auto");
    mount();
}
