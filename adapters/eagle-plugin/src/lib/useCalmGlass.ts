import { useEffect, type RefObject } from "react";
import { loadGlassBend } from "./host.ts";

const IDLE_MS = 140;

/**
 * Glisse's refraction re-samples whatever is behind each glass surface on every frame, and a scrolling grid of real thumbnails
 * sits behind the search bar, which is what made scrolling stutter. Glisse documents data-glisse-refraction="off" as the switch
 * ("it can change at any time"), so bending is switched off while the list moves and back on a moment after it stops. The frost
 * and the lit rim stay either way. Does nothing when the user already turned bending off in Settings.
 */
export function useCalmGlassWhileScrolling(root: RefObject<HTMLElement | null>): void {
    useEffect(() => {
        const el = root.current;
        if (!el) return;
        const html = document.documentElement;
        let timer: ReturnType<typeof setTimeout> | undefined;
        let calm = false;
        const onScroll = (e: Event) => {
            if (!loadGlassBend()) return;
            // Only the results list. Scrolling inside the settings dialog must not toggle the refraction under it (that made the dialog flicker).
            if ((e.target as Element | null)?.closest?.("dialog") || document.querySelector("dialog[open]")) return;
            if (!calm) {
                calm = true;
                html.dataset.glisseRefraction = "off";
            }
            clearTimeout(timer);
            timer = setTimeout(() => {
                calm = false;
                if (loadGlassBend()) html.dataset.glisseRefraction = "on";
            }, IDLE_MS);
        };
        el.addEventListener("scroll", onScroll, { capture: true, passive: true }); // scroll does not bubble; capture reaches .lg-scroll-view
        return () => {
            el.removeEventListener("scroll", onScroll, { capture: true } as EventListenerOptions);
            clearTimeout(timer);
        };
    }, [root]);
}
