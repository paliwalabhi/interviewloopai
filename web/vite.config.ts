// Vite builds the static app that the server serves. In development, /api goes to the server.
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";

import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

// The local server's address. Phase 2 binds to 127.0.0.1 only. Not a secret.
const apiTarget = process.env.INTERVIEWLOOP_API_URL ?? "http://127.0.0.1:8000";

// The pinned Pyodide files the test runner loads from /pyodide/, copied from node_modules at build
// and served from there in development. They never come from a CDN.
const PYODIDE_DIR = join(import.meta.dirname, "node_modules", "pyodide");
const PYODIDE_FILES: Record<string, string> = {
  "pyodide.mjs": "text/javascript",
  "pyodide.asm.mjs": "text/javascript",
  "pyodide.asm.wasm": "application/wasm",
  "python_stdlib.zip": "application/zip",
  "pyodide-lock.json": "application/json",
};

function pyodideFiles(): Plugin {
  return {
    name: "interviewloop-pyodide",
    configureServer(server) {
      server.middlewares.use("/pyodide", (req, res, next) => {
        const name = (req.url ?? "").replace(/^\//, "").split("?")[0] ?? "";
        const type = PYODIDE_FILES[name];
        if (type === undefined) {
          next();
          return;
        }
        res.setHeader("Content-Type", type);
        res.end(readFileSync(join(PYODIDE_DIR, name)));
      });
    },
    generateBundle() {
      for (const name of Object.keys(PYODIDE_FILES)) {
        this.emitFile({
          type: "asset",
          fileName: `pyodide/${name}`,
          source: readFileSync(join(PYODIDE_DIR, name)),
        });
      }
    },
  };
}

// Excalidraw's fonts, which it loads from /excalidraw/fonts/ once the page sets its asset path.
// Copied from node_modules at build and served from there in development, never from a CDN.
const EXCALIDRAW_DIR = join(
  import.meta.dirname,
  "node_modules",
  "@excalidraw",
  "excalidraw",
  "dist",
  "prod",
);

function listFonts(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) =>
    entry.isDirectory()
      ? listFonts(join(dir, entry.name))
      : [relative(EXCALIDRAW_DIR, join(dir, entry.name))],
  );
}

function excalidrawFonts(): Plugin {
  return {
    name: "interviewloop-excalidraw-fonts",
    configureServer(server) {
      const fonts = new Set(listFonts(join(EXCALIDRAW_DIR, "fonts")));
      server.middlewares.use("/excalidraw", (req, res, next) => {
        const name = decodeURIComponent((req.url ?? "").replace(/^\//, "").split("?")[0] ?? "");
        if (!fonts.has(name)) {
          next();
          return;
        }
        res.setHeader("Content-Type", name.endsWith(".woff2") ? "font/woff2" : "text/css");
        res.end(readFileSync(join(EXCALIDRAW_DIR, name)));
      });
    },
    generateBundle() {
      for (const name of listFonts(join(EXCALIDRAW_DIR, "fonts"))) {
        this.emitFile({
          type: "asset",
          fileName: `excalidraw/${name}`,
          source: readFileSync(join(EXCALIDRAW_DIR, name)),
        });
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), pyodideFiles(), excalidrawFonts()],
  // The worker imports the repository's own test runner (tools/problem_runner/run_suite.py).
  // `ws` carries the voice socket through. The Host header is kept, so the server sees its own
  // origin and needs no INTERVIEWLOOP_VOICE_ORIGINS for this.
  server: { proxy: { "/api": { target: apiTarget, ws: true } }, fs: { allow: [".."] } },
  worker: { format: "es" },
  preview: { proxy: { "/api": { target: apiTarget, ws: true } } },
  // Monaco and Excalidraw are large chunks that load only when an interview opens them.
  build: { sourcemap: false, chunkSizeWarningLimit: 3000 },
  // Unit tests only. The browser tests in e2e/ run with Playwright.
  test: { include: ["src/**/*.test.{ts,tsx}"] },
});
