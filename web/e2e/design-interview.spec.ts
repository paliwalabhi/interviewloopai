import { expect, test } from "@playwright/test";

import { fakeConfig, onRealServer, say, start } from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
test.beforeEach(async ({ request }) => {
  if (!onRealServer) await fakeConfig(request, { reply_mode: "checked" });
});

test("a candidate completes a design interview in the browser", async ({ page }) => {
  await start(page, DESIGN);
  const log = page.getByRole("log", { name: "Conversation" });

  await expect(page.getByTestId("total-time")).toHaveText(/5[45]:\d\d left/);

  await say(page, "What peak load should I plan for?");
  await expect(log.locator('[data-role="candidate"]').last()).toContainText("What peak load");
  await expect(log.locator('[data-role="interviewer"]').last()).toContainText("Go on.");

  await say(page, "About one case a second.");
  await expect(log.locator('[data-role="interviewer"]')).toHaveCount(2);
  // The stages are the interviewer's own. Nothing on the page names one.
  await expect(page.getByRole("navigation", { name: "Interview stages" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Next stage/ })).toHaveCount(0);
  await expect(page.getByText(/in this stage|Stage:/)).toHaveCount(0);

  await page.getByRole("button", { name: "End the interview" }).click();
  await expect(page.getByRole("timer")).toHaveText("The interview is over.");
  await expect(log).toContainText("The interview is over.");
  await expect(page.getByLabel("Your message")).toBeDisabled();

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
