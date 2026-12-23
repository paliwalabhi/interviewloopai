import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

// The packages a problem may load are served by the app itself under /pyodide/, beside Pyodide,
// so nothing is fetched from another site during an interview.
test("the built app serves DuckDB under /pyodide/ with the hash in Pyodide's lock", async ({
  request,
}) => {
  const lock = (await (await request.get("/pyodide/pyodide-lock.json")).json()) as {
    packages: Record<string, { file_name: string; sha256: string }>;
  };
  const duckdb = lock.packages.duckdb;
  expect(duckdb).toBeDefined();
  if (!duckdb) return;
  const response = await request.get(`/pyodide/${duckdb.file_name}`);
  expect(response.status()).toBe(200);
  const sha256 = createHash("sha256")
    .update(await response.body())
    .digest("hex");
  expect(sha256).toBe(duckdb.sha256);
});
