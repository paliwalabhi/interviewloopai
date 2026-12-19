import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { currentStage, fakeConfig, onRealServer, readLog, setCode, start } from "./helpers.ts";

const CODING = "Fit messages into a token budget";
const CONTENT = join(import.meta.dirname, "..", "..", "content", "problems", "token-budget");
const source = (name: string) => readFileSync(join(CONTENT, name), "utf8");
const reference = source("solution.py");

/** The hidden tests each wrong solution must fail, from the table in tests/content, so the browser
 * is held to the same list as CPython. */
function wrongFails(): Map<string, string[]> {
  const table = readFileSync(
    join(import.meta.dirname, "..", "..", "tests", "content", "test_token_budget.py"),
    "utf8",
  );
  const from = table.indexOf("WRONG_FAILS");
  const body = table.slice(from, table.indexOf("\n}\n", from));
  const fails = new Map<string, string[]>();
  let current: string[] = [];
  for (const line of body.split("\n")) {
    const key = /^ {4}"(\w+)": \[/.exec(line);
    if (key?.[1]) {
      current = [];
      fails.set(key[1], current);
    }
    const rest = key ? line.slice(key[0].length) : line;
    for (const name of rest.matchAll(/"(test_\w+)"/g)) if (name[1]) current.push(name[1]);
  }
  return fails;
}

/** Clicks "Next stage" until the session is in `stage`. */
async function goTo(page: Page, stage: string): Promise<void> {
  for (let i = 0; i < 5; i += 1) {
    if ((await currentStage(page).textContent()) === stage) return;
    const before = await currentStage(page).textContent();
    await page.getByRole("button", { name: /^Next stage/ }).click();
    await expect(currentStage(page)).not.toHaveText(before ?? "");
  }
  await expect(currentStage(page)).toHaveText(stage);
}

/** Counts the page's requests for the hidden tests. */
function watchHiddenReads(page: Page): { count: number } {
  const reads = { count: 0 };
  page.on("request", (req) => {
    if (req.url().endsWith("/hidden-tests")) reads.count += 1;
  });
  return reads;
}

test.beforeEach(async ({ request }) => {
  if (!onRealServer) await fakeConfig(request, { deadline_mode: "auto", reply_mode: "checked" });
});

test("the hidden tests open when the test stage ends and run once on the latest code", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  const reads = watchHiddenReads(page);
  await start(page, CODING);
  await setCode(page, reference);
  await goTo(page, "Test and extend");
  await page.waitForTimeout(1500); // two state reads in the test stage
  expect(reads.count).toBe(0);

  await goTo(page, "Complexity and wrap-up");
  const result = page.getByTestId("hidden-result");
  await expect(result).toHaveAttribute("data-passed", "16", { timeout: 30_000 });
  await expect(result).toHaveAttribute("data-failed", "0");
  await expect(result).toContainText("16 of 16 hidden tests passed.");
  const loadMs = Number(await result.getAttribute("data-load-ms"));
  const runMs = Number(await result.getAttribute("data-run-ms"));
  console.log(`Hidden run: Pyodide load ${loadMs} ms, run ${runMs} ms`);
  expect(runMs).toBeLessThan(5000);

  await page.waitForTimeout(2500); // more state reads must not run them again
  const log = await readLog(request, page);
  const hidden = log.filter((e) => e.event.kind === "test_run" && e.event.suite === "hidden");
  expect(hidden).toHaveLength(1);
  expect(hidden[0]?.event.provenance).toBe("browser");
  expect(log.find((e) => e.seq === hidden[0]?.event.code_seq)?.event.code).toBe(
    reference.replace(/\r\n/g, "\n"),
  );
  expect(reads.count).toBe(1);
});

const WRONG = wrongFails();

test("the table of wrong solutions was read", () => {
  expect(WRONG.size).toBe(8);
  expect(WRONG.get("no_error_on_overflow")).toEqual([
    "test_required_messages_over_the_budget_raise",
    "test_budget_zero",
  ]);
});

for (const [name, expected] of WRONG) {
  test(`the wrong solution ${name} fails the hidden tests it is listed for`, async ({ page }) => {
    test.setTimeout(120_000);
    await start(page, CODING);
    await setCode(page, source(join("wrong", `${name}.py`)));
    await goTo(page, "Complexity and wrap-up");
    const result = page.getByTestId("hidden-result");
    await expect(result).toHaveAttribute("data-failed", String(expected.length), {
      timeout: 30_000,
    });
    const shown = await result
      .getByRole("list", { name: "Failed tests" })
      .getByRole("listitem")
      .allTextContents();
    expect(shown.sort()).toEqual([...expected].sort());
  });
}

test("ending in the test stage records the hidden run before the interview ends", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await start(page, CODING);
  await setCode(page, reference);
  await goTo(page, "Test and extend");
  await page.getByRole("button", { name: "End the interview" }).click();
  await expect(page.getByRole("link", { name: "Start another interview" })).toBeVisible({
    timeout: 30_000,
  });
  await expect(page.getByTestId("hidden-result")).toHaveAttribute("data-passed", "16");

  const log = await readLog(request, page);
  const kinds = log.map((e) =>
    e.event.kind === "test_run" ? `test_run ${String(e.event.suite)}` : e.event.kind,
  );
  const hiddenAt = kinds.indexOf("test_run hidden");
  expect(hiddenAt).toBeGreaterThan(-1);
  expect(hiddenAt).toBeLessThan(kinds.indexOf("session_ended"));
  expect(log.at(-1)?.event).toMatchObject({ kind: "session_ended", reason: "candidate" });
});

test("ending before the test stage leaves the hidden tests closed", async ({ page, request }) => {
  const reads = watchHiddenReads(page);
  await start(page, CODING);
  await page.getByRole("button", { name: "End the interview" }).click();
  await expect(page.getByRole("link", { name: "Start another interview" })).toBeVisible();
  expect(reads.count).toBe(0);
  const log = await readLog(request, page);
  expect(log.some((e) => e.event.kind === "test_run")).toBe(false);
});
