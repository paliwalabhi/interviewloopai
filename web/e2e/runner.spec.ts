import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { fakeConfig, onRealServer, readLog, start } from "./helpers.ts";

const CODING = "Fit messages into a token budget";
const CONTENT = join(import.meta.dirname, "..", "..", "content", "problems", "token-budget");
const reference = readFileSync(join(CONTENT, "solution.py"), "utf8");
const wrong = readFileSync(join(CONTENT, "wrong", "drops_newest_first.py"), "utf8");

/** Replaces the editor's code with a paste, so Monaco keeps the indentation as it is. */
async function setCode(page: Page, code: string): Promise<void> {
  await page.getByTestId("code-editor").locator(".view-lines").click();
  await page.keyboard.press("ControlOrMeta+A");
  await page.evaluate((text) => {
    const data = new DataTransfer();
    data.setData("text/plain", text);
    document.activeElement?.dispatchEvent(
      new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }),
    );
  }, code);
}

async function runTests(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByRole("button", { name: "Run tests" })).toBeEnabled({ timeout: 30_000 });
}

test.beforeEach(async ({ request }) => {
  if (!onRealServer) await fakeConfig(request, { deadline_mode: "auto", reply_mode: "checked" });
});

test("the visible tests run in Pyodide and each run is recorded on its snapshot", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await start(page, CODING);
  const result = page.getByTestId("test-result");

  // The starter code fails every visible test. The first run loads Python.
  await runTests(page);
  await expect(result).toHaveAttribute("data-failed", "4");
  const loadMs = Number(await result.getAttribute("data-load-ms"));
  const coldRunMs = Number(await result.getAttribute("data-run-ms"));
  console.log(`Pyodide cold load: ${loadMs} ms, first run: ${coldRunMs} ms`);
  expect(loadMs).toBeLessThan(8000);

  // The reference passes them all.
  await setCode(page, reference);
  await runTests(page);
  await expect(result).toHaveAttribute("data-passed", "4");
  await expect(result).toHaveAttribute("data-failed", "0");
  await expect(result).toContainText("4 of 4 visible tests passed.");
  const runMs = Number(await result.getAttribute("data-run-ms"));
  console.log(`Visible run with Pyodide loaded: ${runMs} ms`);
  expect(runMs).toBeLessThan(3000);

  // A wrong solution fails the test it gets wrong.
  await setCode(page, wrong);
  await runTests(page);
  await expect(result).toHaveAttribute("data-failed", "1");
  await expect(page.getByRole("list", { name: "Failed tests" })).toHaveText(
    "test_drops_oldest_first",
  );

  // Each run names the snapshot of the code it ran.
  const log = await readLog(request, page);
  const runs = log.filter((e) => e.event.kind === "test_run");
  expect(runs.map((r) => [r.event.passed, r.event.failed])).toEqual([
    [0, 4],
    [4, 0],
    [3, 1],
  ]);
  for (const run of runs) {
    const snapshot = log.find((e) => e.seq === run.event.code_seq);
    expect(snapshot?.event.kind).toBe("code_snapshot");
    expect(run.event.provenance).toBe("browser");
  }
  expect(log.find((e) => e.seq === runs[1]?.event.code_seq)?.event.code).toBe(
    reference.replace(/\r\n/g, "\n"),
  );
});

test("an endless loop stops after 5 seconds and the next run works", async ({ page, request }) => {
  test.setTimeout(120_000);
  await start(page, CODING);
  await setCode(page, "while True:\n    pass\n");
  const started = Date.now();
  await runTests(page);
  const stoppedAfter = Date.now() - started;
  await expect(page.getByTestId("test-result")).toContainText("ran for more than 5 seconds");
  console.log(`Endless loop stopped after ${stoppedAfter} ms (includes loading Python)`);
  expect(stoppedAfter).toBeGreaterThanOrEqual(5000);

  await setCode(page, reference);
  await runTests(page);
  await expect(page.getByTestId("test-result")).toHaveAttribute("data-passed", "4");
  // The stopped run wrote no result.
  const runs = (await readLog(request, page)).filter((e) => e.event.kind === "test_run");
  expect(runs).toHaveLength(1);
});
