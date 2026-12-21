import { expect, test } from "@playwright/test";

import { currentStage, moveClock, onRealServer, readLog, setCode, start } from "./helpers.ts";

const CODING = "Fit messages into a token budget";
const MINUTE = 60_000;

test.skip(onRealServer, "these tests move the fake server's clock");

test("time moves no stage, and the planned time ends the interview", async ({ page, request }) => {
  await start(page, CODING);
  await moveClock(request, page, 20 * MINUTE);
  await page.waitForTimeout(1500); // two state reads
  await expect(currentStage(page)).toHaveText("Clarify");
  await expect(page.getByRole("log", { name: "Conversation" })).not.toContainText("Approach");
  await expect(page.getByRole("alert").filter({ hasText: "Time is up" })).toHaveCount(0);
  await moveClock(request, page, 25 * MINUTE);
  await expect(page.getByRole("link", { name: "Start another interview" })).toBeVisible();
  const log = await readLog(request, page);
  expect(log.filter((e) => e.event.kind === "phase_entered")).toHaveLength(1);
  expect(log.at(-1)?.event).toMatchObject({ kind: "session_ended", reason: "timer" });
});

test("an interview the clock ends still runs the hidden tests", async ({ page, request }) => {
  test.setTimeout(120_000);
  await start(page, CODING);
  await setCode(page, "def fit_messages(messages, budget, count_tokens):\n    return []\n");
  await expect
    .poll(async () => (await readLog(request, page)).some((e) => e.event.kind === "code_snapshot"))
    .toBe(true);
  await moveClock(request, page, 45 * MINUTE);
  await expect(page.getByTestId("hidden-result")).toHaveAttribute("data-failed", /^[1-9]/, {
    timeout: 60_000,
  });
  const log = await readLog(request, page);
  expect(log.at(-1)?.event).toMatchObject({ kind: "test_run", suite: "hidden" });
});
