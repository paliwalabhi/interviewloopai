import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

// The packages a problem may load, and what they depend on, are served by the app itself under
// /pyodide/, beside Pyodide, so nothing is fetched from another site during an interview.
const LISTED = JSON.parse(
  readFileSync(join(import.meta.dirname, "..", "..", "tools", "pyodide", "packages.json"), "utf8"),
) as string[];

test("the built app serves every listed package and its dependencies with the lock's hashes", async ({
  request,
}) => {
  const lock = (await (await request.get("/pyodide/pyodide-lock.json")).json()) as {
    packages: Record<string, { file_name: string; sha256: string; depends?: string[] }>;
  };
  const names = new Set<string>();
  const visit = (name: string): void => {
    if (names.has(name)) return;
    names.add(name);
    for (const dep of lock.packages[name]?.depends ?? []) visit(dep);
  };
  for (const name of LISTED) visit(name);
  expect([...names].sort()).toEqual(
    ["duckdb", "numpy", "pandas", "python-dateutil", "pytz", "six"].sort(),
  );
  for (const name of names) {
    const entry = lock.packages[name];
    expect(entry, name).toBeDefined();
    if (!entry) continue;
    const response = await request.get(`/pyodide/${entry.file_name}`);
    expect(response.status(), name).toBe(200);
    const sha256 = createHash("sha256")
      .update(await response.body())
      .digest("hex");
    expect(sha256, name).toBe(entry.sha256);
  }
});
