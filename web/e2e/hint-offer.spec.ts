import { expect, test } from "@playwright/test";

import { fakeConfig, moveClock, onRealServer, readLog, say, start } from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
const MINUTE = 60_000;

test.skip(onRealServer, "the offer time and the clock are fake server settings");

test.beforeEach(async ({ request }) => {
  await fakeConfig(request, {
    deadline_mode: "warn",
    reply_mode: "checked",
    hint_offer_minutes: 6,
  });
});

test.afterEach(async ({ request }) => {
  await fakeConfig(request, { deadline_mode: "auto", hint_offer_minutes: 0 });
});

test("after quiet time the interviewer offers a hint, and gives it only after yes", async ({
  page,
  request,
}) => {
  test.setTimeout(60_000);
  await start(page, DESIGN);
  const log = page.getByRole("log", { name: "Conversation" });
  const nudges: number[] = [];
  page.on("request", (req) => {
    if (req.url().endsWith("/nudge")) nudges.push(Date.now());
  });

  // Not quiet long enough yet: nudges write nothing.
  await page.waitForTimeout(11_000);
  expect(nudges.length).toBeGreaterThan(0);
  await expect(log.locator('[data-role="hint_offer"]')).toHaveCount(0);

  await moveClock(request, page, 6 * MINUTE);
  await expect(log.locator('[data-role="hint_offer"]')).toHaveText(/Would you like a hint\?/, {
    timeout: 15_000,
  });

  // The offer is written once, however many nudges follow while it waits.
  await page.waitForTimeout(11_000);
  const offers = (await readLog(request, page)).filter(
    (e) => e.event.kind === "probe" && e.event.topic === "hint_offer",
  );
  expect(offers).toHaveLength(1);

  await say(page, "Yes please");
  await expect(log.locator('[data-role="hint"]')).toContainText("Hint 1");
});

test("a candidate who keeps talking gets no offer", async ({ page, request }) => {
  test.setTimeout(60_000);
  await start(page, DESIGN);
  const log = page.getByRole("log", { name: "Conversation" });
  await moveClock(request, page, 5 * MINUTE);
  await say(page, "I would start with the case table.");
  await expect(log.locator('[data-role="interviewer"]').last()).toContainText("Go on.");
  await moveClock(request, page, 5 * MINUTE);
  await page.waitForTimeout(11_000);
  await expect(log.locator('[data-role="hint_offer"]')).toHaveCount(0);
});
