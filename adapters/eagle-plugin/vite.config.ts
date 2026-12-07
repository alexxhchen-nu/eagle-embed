import fs from "node:fs";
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

/** Ships src/locales/*.json as dist/_locales/*.json, the layout Eagle's i18n expects (it localises the plugin's name from them). */
function eagleLocales(): Plugin {
    const dir = path.resolve(import.meta.dirname, "src/locales");
    return {
        name: "eagle-locales",
        generateBundle() {
            for (const file of fs.readdirSync(dir)) {
                this.emitFile({ type: "asset", fileName: `_locales/${file}`, source: fs.readFileSync(path.join(dir, file), "utf8") });
            }
        },
    };
}

/** Ships the project LICENSE and THIRD_PARTY_NOTICES.md inside the plugin folder: the bundled code and fonts require their notices to travel with it. */
function licenseFiles(): Plugin {
    const root = path.resolve(import.meta.dirname, "..", "..");
    return {
        name: "eagle-license-files",
        generateBundle() {
            for (const file of ["LICENSE", "THIRD_PARTY_NOTICES.md"]) {
                this.emitFile({ type: "asset", fileName: file, source: fs.readFileSync(path.join(root, file), "utf8") });
            }
        },
    };
}

export default defineConfig({
    base: "./",
    plugins: [react(), tailwindcss(), classicScripts(), eagleLocales(), licenseFiles()],
    resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
    worker: { format: "iife" },
    build: {
        target: "chrome108", // Eagle 4.0 = Electron 22 = Chromium 108
        cssTarget: "chrome108",
        outDir: "dist",
        emptyOutDir: true,
        modulePreload: false,
        cssCodeSplit: false,
        rolldownOptions: { output: { format: "iife", inlineDynamicImports: true } },
    },
});
