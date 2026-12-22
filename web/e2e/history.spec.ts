import { expect, test } from "@playwright/test";

import { say, sessionId, start } from "./helpers.ts";

const CODING = "Fit messages into a token budget";
const DESIGN = "Support agents sharing one customer case";

test("every past interview is listed after a reload, and each one opens", async ({ page }) => {
  await start(page, CODING);
  const coding = sessionId(page);
  await say(page, "Can a pinned message be dropped?");
  await page.getByRole("button", { name: "End the interview" }).click();
  await expect(page.getByText("The interview is over.").first()).toBeVisible();

  await start(page, DESIGN);
  const design = sessionId(page);

  await page.goto("/");
  await page.getByRole("link", { name: "Your interviews" }).click();
  await page.reload();
  // Newest first. Other tests' interviews on the same server come after these two.
  const rows = page.getByRole("list", { name: "Your interviews" }).getByRole("listitem");
  await expect(rows.nth(0)).toContainText(DESIGN);
  await expect(rows.nth(0)).toContainText("In progress");
  await expect(rows.nth(1)).toContainText(CODING);
  await expect(rows.nth(1)).toContainText("Ended");

  await rows.nth(1).getByRole("link", { name: "Scorecard" }).click();
  await expect(page).toHaveURL(new RegExp(`session=${coding}#scorecard$`));
  await expect(page.getByTestId("scorecard")).toBeVisible();

  await page.goBack();
  await rows.nth(0).getByRole("link", { name: "Open" }).click();
  await expect(page).toHaveURL(new RegExp(`session=${design}$`));
  await expect(page.getByRole("heading", { name: DESIGN })).toBeVisible();
});
