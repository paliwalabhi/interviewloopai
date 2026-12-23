import { expect, test } from "@playwright/test";

import { endInterview, start } from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
const CODING = "Fit messages into a token budget";

test.use({ viewport: { width: 1280, height: 800 } });

test("ending asks first, and going on leaves the interview open", async ({ page }) => {
  await start(page, DESIGN);
  await page.getByRole("button", { name: "End the interview" }).click();
  await page.getByRole("button", { name: "Keep going" }).click();
  await expect(page.getByRole("button", { name: "End the interview" })).toBeFocused();
  await expect(page.getByLabel("Your message")).toBeEnabled();
  await expect(page.getByRole("timer")).toContainText("left");

  await endInterview(page);
  await expect(page.getByRole("timer")).toHaveText("The interview is over.");
});

for (const [kind, title] of [
  ["coding", CODING],
  ["design", DESIGN],
] as const) {
  test(`a live ${kind} interview fits the window, with the work beside the talk`, async ({
    page,
  }) => {
    await start(page, title);
    await expect(page.getByLabel("Your message")).toBeInViewport();
    await expect(page.getByRole("button", { name: "End the interview" })).toBeInViewport();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollHeight - window.innerHeight,
    );
    expect(overflow).toBeLessThanOrEqual(0);
    const work = await page.getByTestId("work").boundingBox();
    const talk = await page.getByTestId("talk").boundingBox();
    expect(work?.width ?? 0).toBeGreaterThan((talk?.width ?? Infinity) * 1.8);
  });
}

test("a narrow window puts the interviewer above the work", async ({ page }) => {
  await page.setViewportSize({ width: 700, height: 800 });
  await start(page, DESIGN);
  const work = await page.getByTestId("work").boundingBox();
  const talk = await page.getByTestId("talk").boundingBox();
  expect(talk?.y ?? Infinity).toBeLessThan(work?.y ?? 0);
});

test("the screen and the editor follow the system's dark setting", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await start(page, CODING);
  const editor = page.getByTestId("code-editor").locator(".monaco-editor").first();
  const background = () =>
    page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
  await expect(editor).toHaveClass(/(^| )vs( |$)/);
  const light = await background();

  await page.emulateMedia({ colorScheme: "dark" });
  await expect(editor).toHaveClass(/vs-dark/);
  expect(await background()).not.toBe(light);
});
