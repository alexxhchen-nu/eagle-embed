import path from "node:path";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/**
 * Eagle loads the plugin from file://. Module scripts and `crossorigin` requests do not load there (the origin is
 * opaque), so the built page must use one classic deferred script and plain stylesheet links.
 */
function classicScripts(): Plugin {
    return {
        name: "eagle-classic-scripts",
        enforce: "post",
        transformIndexHtml(html) {
            return html
                .replace(/<script type="module" crossorigin /g, "<script defer ")
                .replace(/\scrossorigin(?:="[^"]*")?/g, "");
        },
    };
}

export default defineConfig({
    base: "./",
    plugins: [react(), tailwindcss(), classicScripts()],
    resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
    worker: { format: "iife" },
    build: {
        target: "chrome120",
        outDir: "dist",
        emptyOutDir: true,
        modulePreload: false,
        cssCodeSplit: false,
        rolldownOptions: { output: { format: "iife", inlineDynamicImports: true } },
    },
});
