// Vite builds the static app that the server serves. In development, /api goes to the server.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The local server's address. Phase 2 binds to 127.0.0.1 only. Not a secret.
const apiTarget = process.env.INTERVIEWLOOP_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": apiTarget } },
  preview: { proxy: { "/api": apiTarget } },
  // Monaco is one large chunk that loads only when a coding interview opens the editor.
  build: { sourcemap: false, chunkSizeWarningLimit: 3000 },
  // Unit tests only. The browser tests in e2e/ run with Playwright.
  test: { include: ["src/**/*.test.{ts,tsx}"] },
});
