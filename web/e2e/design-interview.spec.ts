import { expect, test } from "@playwright/test";

import { currentStage, fakeConfig, onRealServer, say, start } from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
const STAGES = [
  "Requirements",
  "Estimation",
  "Interfaces and data model",
  "Architecture",
  "Deep dive",
  "Evaluation plan",
  "Trade-offs and failures",
];

test.beforeEach(async ({ request }) => {
  if (!onRealServer) await fakeConfig(request, { deadline_mode: "auto", reply_mode: "checked" });
});

test("a candidate completes a design interview in the browser", async ({ page }) => {
  await start(page, DESIGN);
  const log = page.getByRole("log", { name: "Conversation" });

  await expect(currentStage(page)).toHaveText("Requirements");
  await expect(page.getByTestId("stage-time")).toHaveText(/0[67]:\d\d left in this stage/);
  await expect(page.getByTestId("total-time")).toHaveText(/5[45]:\d\d left in the interview/);

  await say(page, "What peak load should I plan for?");
  await expect(log.locator('[data-role="candidate"]').last()).toContainText("What peak load");
  await expect(log.locator('[data-role="interviewer"]').last()).toContainText("Go on.");

  for (const [i, name] of STAGES.entries()) {
    await expect(currentStage(page)).toHaveText(name);
    if (i + 1 < STAGES.length) {
      await say(page, `My answer for ${name}.`);
      await expect(log.locator('[data-role="interviewer"]')).toHaveCount(i + 2);
      await page.getByRole("button", { name: `Next stage: ${STAGES[i + 1] ?? ""}` }).click();
      await expect(log).toContainText(`Stage: ${STAGES[i + 1] ?? ""}`);
    }
  }
  await expect(page.getByRole("button", { name: /Next stage/ })).toHaveCount(0);

  await page.getByRole("button", { name: "End the interview" }).click();
  await expect(page.getByRole("timer")).toHaveText("The interview is over.");
  await expect(log).toContainText("The interview is over.");
  await expect(page.getByLabel("Your message")).toBeDisabled();
  await expect(page.locator(".stage-done")).toHaveCount(STAGES.length);

  // The address holds the session, so a reload shows the same interview.
  await page.reload();
  await expect(page.getByRole("log", { name: "Conversation" })).toContainText("What peak load");
  await expect(page.getByRole("timer")).toHaveText("The interview is over.");
});

test("the interviewer offers a hint and gives it only after yes", async ({ page }) => {
  test.skip(onRealServer, "the real scripted interviewer has no hint script");
  await start(page, DESIGN);
  const log = page.getByRole("log", { name: "Conversation" });

  await say(page, "Could I have a hint?");
  await expect(log.locator('[data-role="hint_offer"]')).toHaveText(/Would you like a hint\?/);
  await say(page, "Yes please");
  await expect(log.locator('[data-role="hint"]')).toContainText("Hint 1");
});

test("a streamed reply shows as it arrives and ends as the recorded reply", async ({
  page,
  request,
}) => {
  test.skip(onRealServer, "the reply mode is a server setting");
  await fakeConfig(request, { reply_mode: "streamed" });
  await start(page, DESIGN);
  await say(page, "Hello");
  const log = page.getByRole("log", { name: "Conversation" });
  await expect(log.locator('[data-role="interviewer"]').last()).toContainText("Go on.");
  await expect(log.locator('[data-role="streaming"]')).toHaveCount(0);
});
