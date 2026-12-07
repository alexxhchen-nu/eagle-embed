import { createElement, type ReactElement } from "react";

/** Parses a static SVG string into React elements (our own exported icons, never user input). */
function convert(node: Element, key: number, drop: boolean): ReactElement {
    const props: Record<string, string | number> = { key };
    for (const attr of Array.from(node.attributes)) {
        if (drop && (attr.name === "width" || attr.name === "height")) continue;
        const name =
            attr.name === "class"
                ? "className"
                : attr.name.replace(/-([a-z])/g, (_, c: string) => c.toUpperCase());
        props[name] = attr.value;
    }
    const children = Array.from(node.children).map((c, i) => convert(c, i, false));
    return createElement(node.tagName, props, ...children);
}

export function svgToElement(raw: string): ReactElement {
    const doc = new DOMParser().parseFromString(raw, "image/svg+xml");
    return convert(doc.documentElement, 0, true);
}
