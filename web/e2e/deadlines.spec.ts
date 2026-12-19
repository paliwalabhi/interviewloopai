import { expect, test } from "@playwright/test";

import {
  currentStage,
  fakeConfig,
  moveClock,
  onRealServer,
  overrunWarning,
  start,
} from "./helpers.ts";

const CODING = "Fit messages into a token budget";
const MINUTE = 60_000;

test.skip(onRealServer, "these tests move the fake server's clock");

test("auto mode moves to the next stage at the deadline", async ({ page, request }) => {
  await fakeConfig(request, { deadline_mode: "auto" });
  await start(page, CODING);
  await expect(currentStage(page)).toHaveText("Clarify");
  await moveClock(request, page, 5 * MINUTE + 1000);
  await expect(currentStage(page)).toHaveText("Approach");
  await expect(page.getByRole("log", { name: "Conversation" })).toContainText("Stage: Approach");
  await expect(overrunWarning(page)).toHaveCount(0);
});

test("grace mode warns, counts down, then moves on", async ({ page, request }) => {
  await fakeConfig(request, { deadline_mode: "grace", grace_seconds: 60 });
  await start(page, CODING);
  await moveClock(request, page, 5 * MINUTE + 10_000);
  const warning = overrunWarning(page);
  await expect(warning).toHaveText(/Time is up for this stage\. It moves on in 00:[45]\d\./);
  await expect(page.getByTestId("stage-time")).toHaveText(/Over by 00:1\d/);
  await expect(currentStage(page)).toHaveText("Clarify");
  await moveClock(request, page, MINUTE);
  await expect(currentStage(page)).toHaveText("Approach");
  await expect(warning).toHaveCount(0);
});

test("warn mode warns and never moves on by itself", async ({ page, request }) => {
  await fakeConfig(request, { deadline_mode: "warn" });
  await start(page, CODING);
  await moveClock(request, page, 30 * MINUTE);
  await expect(overrunWarning(page)).toHaveText(
    "Time is up for this stage. Move on when you are ready.",
  );
  await expect(currentStage(page)).toHaveText("Clarify");
  await page.getByRole("button", { name: "Next stage: Approach" }).click();
  await expect(currentStage(page)).toHaveText("Approach");
  await expect(overrunWarning(page)).toHaveCount(0);
});
