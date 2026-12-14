import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

// The Python backend: `python -m feschtgsport serve --port 8096`.
const backend = process.env.FESCHTGSPORT_BACKEND ?? "http://127.0.0.1:8096";

/** Loads the fonts of the first paint together with the styles instead of after them. */
function preloadFonts(names: string[]): Plugin {
  return {
    name: "preload-fonts",
    apply: "build",
    transformIndexHtml: {
      order: "post",
      handler: (_, { bundle }) =>
        Object.keys(bundle ?? {})
          .filter((file) => names.some((name) => file.includes(name) && file.endsWith(".woff2")))
          .map((file) => ({
            tag: "link",
            attrs: { rel: "preload", href: `/${file}`, as: "font", type: "font/woff2", crossorigin: true },
            injectTo: "head",
          })),
    },
  };
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), preloadFonts(["barlow-condensed-latin-500", "barlow-condensed-latin-600", "figtree-latin-400"])],
  server: { port: 5173, proxy: { "/api": backend } },
  build: {
    // Part of the Python package: FastAPI serves page and API on one port.
    outDir: "../feschtgsport/web/dist",
    emptyOutDir: true,
    chunkSizeWarningLimit: 700,
    rolldownOptions: {
      // React in its own file: it changes rarely, so browsers keep it across updates.
      output: { codeSplitting: { groups: [{ name: "react", test: /node_modules\/(react|react-dom|scheduler)\// }] } },
    },
  },
  test: { environment: "jsdom", setupFiles: "src/test-setup.ts", restoreMocks: true },
});
