import { expect, type Page, test } from "@playwright/test";

import {
  API,
  endAndEvaluate,
  endInterview,
  fakeConfig,
  onRealServer,
  readLog,
  say,
  sessionId,
  start,
} from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
const LABEL = "Scores are not yet validated against human interviewers.";

test.skip(onRealServer, "the scoring result is a fake server setting");

test.beforeEach(async ({ request }) => {
  await fakeConfig(request, {
    reply_mode: "checked",
    scoring: "evaluated",
    scoring_delay_ms: 1500,
  });
});

test.afterEach(async ({ request }) => {
  await fakeConfig(request, { scoring: "evaluated", scoring_delay_ms: 1500 });
});

/** Sits a short design interview with these turns, then ends it. */
async function finish(page: Page, turns: string[]): Promise<void> {
  await start(page, DESIGN);
  const log = page.getByRole("log", { name: "Conversation" });
  for (const [i, text] of turns.entries()) {
    await say(page, text);
    await expect(log.locator('[data-role="interviewer"]')).toHaveCount(i + 1);
  }
  await endAndEvaluate(page);
}

test("the candidate reads a scorecard whose quotes link to the events that hold them", async ({
  page,
  request,
}) => {
  await finish(page, ["What peak load should I plan for?", "I would put a version on each case."]);
  const card = page.getByTestId("scorecard");
  await expect(card.getByRole("status")).toContainText("Scoring your interview");
  await expect(card.locator(".scorecard-body")).toHaveAttribute("data-status", "evaluated", {
    timeout: 15_000,
  });
  await expect(card).toContainText(LABEL);
  await expect(card).toContainText("Level 3 of 4");
  await expect(card).toContainText("Low confidence");
  await expect(card).toContainText("Did they name a failure mode?");

  const log = await readLog(request, page);
  const links = card.locator("a.quote");
  await expect(links).toHaveCount(2);
  // The areas start closed, and the report sits above the work.
  await expect(links.first()).toBeHidden();
  const report = await card.boundingBox();
  const work = await page.getByTestId("work").boundingBox();
  expect(report?.y ?? Infinity).toBeLessThan(work?.y ?? 0);
  await card.getByRole("button", { name: "Open all" }).click();
  for (const link of await links.all()) {
    const href = (await link.getAttribute("href")) ?? "";
    const seq = Number(new URLSearchParams(href).get("seq"));
    const quote = ((await link.textContent()) ?? "").replace(/^“|”$/g, "");
    const event = log.find((e) => e.seq === seq)?.event;
    expect(String(event?.text)).toContain(quote);
  }

  const first = links.first();
  const seq = await first.getAttribute("data-seq");
  await first.click();
  await expect(page).toHaveURL(new RegExp(`[?&]seq=${seq ?? ""}$`));
  // The replay marks the event the quote came from.
  await expect(page.locator(`#event-${seq ?? ""}`)).toHaveAttribute("aria-current", "true");
  await expect(page.locator(`#event-${seq ?? ""}`)).toContainText("What peak load");
  // Back from the replay, the areas are as they were left.
  await page.goBack();
  await expect(links.first()).toBeVisible();
});

test("an ended interview is not scored until the candidate asks, even after a reload", async ({
  page,
  request,
}) => {
  await start(page, DESIGN);
  const id = sessionId(page);
  await endInterview(page);
  const card = page.getByTestId("scorecard");
  const button = card.getByRole("button", { name: "Evaluate now" });
  await expect(button).toBeVisible();

  await page.goto("/?view=history");
  const row = page.locator(`[data-session="${id}"]`);
  await expect(row).toContainText("Not scored yet");
  await row.getByRole("link", { name: "Scorecard" }).click();
  await page.reload();
  await expect(button).toBeVisible();
  const status = async (): Promise<unknown> =>
    (await request.get(`${API}/api/sessions/${id}/evaluation`)).json();
  expect(await status()).toMatchObject({ status: "not_started", attempts: 0 });

  await button.dblclick();
  await expect(card.locator(".scorecard-body")).toHaveAttribute("data-status", "evaluated", {
    timeout: 15_000,
  });
  expect(await status()).toMatchObject({ attempts: 1 });
});

test("a failed evaluation shows as failed, with the label and no level", async ({
  page,
  request,
}) => {
  await fakeConfig(request, { scoring: "failed" });
  await finish(page, ["Hello"]);
  const card = page.getByTestId("scorecard");
  await expect(card).toContainText("The scoring failed", { timeout: 15_000 });
  await expect(card).toContainText(LABEL);
  await expect(card).not.toContainText("Level ");
});

test("a rescore adds an evaluation, and a dispute is saved without changing the score", async ({
  page,
}) => {
  await finish(page, ["What peak load should I plan for?"]);
  const card = page.getByTestId("scorecard");
  const body = card.locator(".scorecard-body");
  await expect(body).toHaveAttribute("data-status", "evaluated", { timeout: 15_000 });
  const firstId = Number(await body.getAttribute("data-evaluation"));

  await card.getByRole("button", { name: "Score again" }).click();
  await expect(body).toHaveAttribute("data-evaluation", String(firstId + 1), { timeout: 15_000 });

  const form = card.getByRole("form", { name: "This score is wrong" });
  await form.getByRole("combobox").selectOption({ label: "Requirements" });
  await form.getByRole("textbox").fill("I did ask about the load twice.");
  await form.getByRole("button", { name: "Send" }).click();
  await expect(form).toContainText("Your reason is saved. It doesn't change the score.");
  await expect(card).toContainText("Level 3 of 4");
});

test("a server without scoring says so", async ({ page, request }) => {
  await fakeConfig(request, { scoring: "off" });
  await start(page, DESIGN);
  await endInterview(page);
  const card = page.getByTestId("scorecard");
  await expect(card).toContainText("Scoring is turned off");
  await expect(card.getByRole("button", { name: "Evaluate now" })).toHaveCount(0);
});

test("a scorecard of 6 dimensions with 30 quotes renders in under 200 ms", async ({
  page,
  request,
}) => {
  await fakeConfig(request, { scoring: "big", scoring_delay_ms: 500 });
  await finish(page, ["First point.", "Second point.", "Third point."]);
  const card = page.getByTestId("scorecard");
  await expect(card).toHaveAttribute("data-render-ms", /\d+/, { timeout: 15_000 });
  await expect(card.locator(".dimension")).toHaveCount(6);
  await expect(card.locator("a.quote")).toHaveCount(30);
  const ms = Number(await card.getAttribute("data-render-ms"));
  console.log(`Scorecard with 6 dimensions and 30 quotes rendered in ${ms} ms`);
  expect(ms).toBeLessThan(200);
});
