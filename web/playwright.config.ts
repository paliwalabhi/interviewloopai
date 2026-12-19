// Browser tests. By default they run against the fake server in e2e/fake-server.ts, which
// follows docs/api.md. Set E2E_API_URL to run them against a real server instead; the tests that
// need the fake's clock and settings are then skipped.
import { defineConfig, devices } from "@playwright/test";

const FAKE_PORT = 8765;
const WEB_PORT = 4173;
const realApi = process.env.E2E_API_URL;
const apiUrl = realApi ?? `http://127.0.0.1:${FAKE_PORT}`;

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    ...(realApi
      ? []
      : [
          {
            command: "node e2e/fake-server.ts",
            url: `http://127.0.0.1:${FAKE_PORT}/api/health`,
            env: { FAKE_API_PORT: String(FAKE_PORT) },
            reuseExistingServer: false,
          },
        ]),
    {
      command: `npm run build && npx vite preview --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      env: { INTERVIEWLOOP_API_URL: apiUrl },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
