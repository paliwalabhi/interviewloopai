import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { fakeConfig, onRealServer, readLog, setCode, start } from "./helpers.ts";

const SQL = "Count each member's loans";
const SAMPLE = join(import.meta.dirname, "..", "..", "tests", "content_format", "sample_sql");
const reference = readFileSync(join(SAMPLE, "solution.sql"), "utf8");

async function runTests(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByRole("button", { name: "Run tests" })).toBeEnabled({ timeout: 60_000 });
}

test.beforeEach(async ({ request }) => {
  test.skip(onRealServer, "No SQL problem ships in content/ yet, so only the fake server has one");
  await fakeConfig(request, { reply_mode: "checked" });
});

test("an SQL query runs on DuckDB in the browser, shows its rows and is tested", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await start(page, SQL, "Data (sample)");
  await expect(page.getByRole("region", { name: "Tables" })).toContainText("create table loans");
  const result = page.getByTestId("test-result");
  const rows = page.getByRole("table", { name: "Query result" });

  // The starter query lists the names only. Its first run loads Python and DuckDB.
  await runTests(page);
  await expect(result).toHaveAttribute("data-passed", "1");
  await expect(result).toHaveAttribute("data-failed", "1");
  await expect(rows).toContainText("ana");
  console.log(`Pyodide and DuckDB cold load: ${await result.getAttribute("data-load-ms")} ms`);

  // The reference query passes both visible tests and shows the counts.
  await setCode(page, reference);
  await runTests(page);
  await expect(result).toHaveAttribute("data-failed", "0");
  await expect(rows.getByRole("columnheader")).toHaveText(["name", "loans"]);
  await expect(rows.getByRole("row").nth(1)).toHaveText("ana3");

  // Snapshots of an SQL round say they are SQL.
  const log = await readLog(request, page);
  const snapshots = log.filter((e) => e.event.kind === "code_snapshot");
  expect(snapshots.length).toBeGreaterThan(0);
  expect(snapshots.every((e) => e.event.language === "sql")).toBe(true);
});
