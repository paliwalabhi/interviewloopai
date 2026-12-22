import { readFile } from "node:fs/promises";

import { expect, test } from "@playwright/test";

import { say, sessionId, start } from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
const SAID = "I would keep a version number on each case.";

test("a tester tries again, leaves feedback and sends the owner one file", async ({ page }) => {
  await start(page, DESIGN);
  const first = sessionId(page);
  await say(page, SAID);
  await page.getByRole("button", { name: "End the interview" }).click();
  await expect(page.getByTestId("scorecard")).toBeVisible();

  const feedback = page.getByRole("form", { name: "Feedback" });
  await feedback.getByLabel("4").check();
  await feedback.getByLabel("What would make it more useful?").fill("More follow-up questions.");
  await feedback.getByRole("button", { name: "Send feedback" }).click();
  await expect(feedback).toContainText("Thanks, saved.");

  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page).not.toHaveURL(new RegExp(`session=${first}`));
  await expect(page.getByRole("heading", { name: DESIGN })).toBeVisible();
  const second = sessionId(page);

  await page.goto("/?view=history");
  const group = page.getByRole("list", { name: "Your interviews" }).getByRole("listitem").first();
  await expect(group).toContainText("Attempt 1");
  await expect(group).toContainText("Attempt 2");
  await expect(group.locator(`[data-session="${second}"]`)).toBeVisible();

  // Unticked, the file holds no transcript.
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export" }).click();
  const file = await (await download).path();
  const data = JSON.parse(await readFile(file, "utf8")) as {
    transcripts_included: boolean;
    sessions: { session_id: string; feedback: { rating: number }[]; transcript: unknown }[];
  };
  expect(data.transcripts_included).toBe(false);
  const mine = data.sessions.find((s) => s.session_id === first);
  expect(mine?.feedback.map((f) => f.rating)).toEqual([4]);
  expect(mine?.transcript).toBeNull();
  expect(JSON.stringify(data)).not.toContain(SAID);

  // Ticked, it does.
  await page.getByLabel("Include what was said").check();
  const withWords = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export" }).click();
  const text = await readFile(await (await withWords).path(), "utf8");
  expect(text).toContain(SAID);
});
