import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";
import { TooltipProvider } from "@/components/motion/tooltip";
import { applyGlassBend, applyTheme, loadGlassBend } from "@/lib/host";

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
        try { applyTheme(eagle!.app?.theme); } catch { applyTheme("auto"); }
        mount();
    });
    eagle.onPluginShow(() => window.dispatchEvent(new Event("plugin-show")));
    eagle.onThemeChanged(applyTheme);
} else {
    applyTheme("auto");
    mount();
}
