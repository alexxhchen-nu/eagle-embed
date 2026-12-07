import { useMemo, type ReactElement } from "react";
import { svgToElement } from "@/lib/svg";

export const ICON_NAMES = [
    "search", "similar", "back", "select-all", "settings", "refresh",
    "check", "alert", "image", "database", "sparkle", "close",
] as const;
export type IconName = (typeof ICON_NAMES)[number];
type Variant = "line" | "duotone";

const files = import.meta.glob("../assets/icons/*/*.svg", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const cache = new Map<string, ReactElement>();

/** An icon as an SVG element. `line` icons use currentColor (pass them to Glisse `icon` props); `duotone` keep their colours. */
export function icon(name: IconName, variant: Variant = "line"): ReactElement {
    const key = `${variant}/${name}`;
    let el = cache.get(key);
    if (!el) {
        const raw = files[`../assets/icons/${variant}/${name}.svg`];
        if (!raw) throw new Error(`missing icon ${key}`);
        el = svgToElement(raw);
        cache.set(key, el);
    }
    return el;
}

/** A duotone icon at a fixed pixel size, for status and empty-state art. */
export function DuotoneIcon({ name, size = 16, className }: { name: IconName; size?: number; className?: string }) {
    const el = useMemo(() => icon(name, "duotone"), [name]);
    return (
        <span className={className} style={{ display: "inline-flex", width: size, height: size }} aria-hidden="true">
            <span style={{ display: "contents" }}>{el}</span>
        </span>
    );
}
