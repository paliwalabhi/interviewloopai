import { expect, type Page, test } from "@playwright/test";

import { AI_ROLE, API, chooseRole, onRealServer, sessionId } from "./helpers.ts";

const BACKEND = "Backend (sample)";
const CODING = "Fit messages into a token budget";
const DESIGN = "Support agents sharing one customer case";

function heading(page: Page, name: string) {
  return page.getByRole("heading", { name });
}

test("the first page asks for a role, then a level, then shows that role's interviews", async ({
  page,
  request,
}) => {
  test.skip(onRealServer, "The sample role with two levels is the fake server's");
  await page.goto("/");
  await expect(heading(page, "Choose a role")).toBeVisible();
  await expect(page.getByRole("button", { name: AI_ROLE, exact: true })).toBeVisible();
  // No interview is offered before a role and level are chosen.
  await expect(page.getByText(CODING)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Start", exact: true })).toHaveCount(0);

  await page.getByRole("button", { name: BACKEND, exact: true }).click();
  await expect(page).toHaveURL(/\/\?role=backend-sample$/);
  await expect(heading(page, "Choose your level")).toBeFocused();
  await expect(page.getByText(CODING)).toHaveCount(0);

  await page.getByRole("button", { name: "Mid-level", exact: true }).click();
  await expect(page).toHaveURL(/\/\?role=backend-sample&level=mid$/);
  await expect(heading(page, "Choose an interview")).toBeFocused();
  const choices = page.getByRole("navigation", { name: "Your choices" });
  await expect(choices).toContainText(BACKEND);
  await expect(choices).toContainText("Mid-level");
  // Only the chosen role's interviews: its coding and SQL rounds, not the AI role's design one.
  await expect(page.getByText(CODING)).toBeVisible();
  await expect(page.getByText("Count each member's loans")).toBeVisible();
  await expect(page.getByText(DESIGN)).toHaveCount(0);

  await page
    .getByRole("listitem")
    .filter({ hasText: CODING })
    .getByRole("button", { name: "Start", exact: true })
    .click();
  await expect(page).toHaveURL(/\?session=[A-Za-z0-9_-]+$/);
  const session = (await (await request.get(`${API}/api/sessions/${sessionId(page)}`)).json()) as {
    job_level: string;
  };
  expect(session.job_level).toBe("mid");

  // Back from the interview returns to the same role and level.
  await page.goBack();
  await expect(heading(page, "Choose an interview")).toBeVisible();
  await expect(choices).toContainText("Mid-level");
});

test("each step goes back with its Change button, the browser's Back and a reload", async ({
  page,
}) => {
  test.skip(onRealServer, "The sample role with two levels is the fake server's");
  // A shared link opens the interviews of that role and level.
  await page.goto("/?role=backend-sample&level=senior");
  await expect(heading(page, "Choose an interview")).toBeVisible();

  await page.getByRole("button", { name: "Change level" }).click();
  await expect(page).toHaveURL(/\/\?role=backend-sample$/);
  await expect(heading(page, "Choose your level")).toBeFocused();

  await page.goBack();
  await expect(heading(page, "Choose an interview")).toBeFocused();
  await expect(page.getByRole("navigation", { name: "Your choices" })).toContainText("Senior");

  await page.getByRole("button", { name: "Change role" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(heading(page, "Choose a role")).toBeFocused();

  await page.goBack();
  await expect(heading(page, "Choose an interview")).toBeVisible();
  await page.getByRole("button", { name: "Change level" }).click();
  await page.reload();
  await expect(heading(page, "Choose your level")).toBeVisible();
});

test("a role with one level skips the level step and says which level it is", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: AI_ROLE, exact: true }).click();
  await expect(heading(page, "Choose an interview")).toBeFocused();
  await expect(heading(page, "Choose your level")).toHaveCount(0);
  const choices = page.getByRole("navigation", { name: "Your choices" });
  await expect(choices).toContainText("Senior, the only level for this role");
  await expect(choices.getByRole("button", { name: "Change level" })).toHaveCount(0);
  await expect(page.getByText(CODING)).toBeVisible();
  await expect(page.getByText(DESIGN)).toBeVisible();
});

test("Start all rounds asks for the role's rounds in order, at the chosen level", async ({
  page,
}) => {
  test.skip(onRealServer, "The sample role with two levels is the fake server's");
  await chooseRole(page, BACKEND, "Mid-level");
  // The fake server runs one question per interview, so the test stops the request once it is
  // sent and checks what it asked for. docs/api.md covers the rest.
  await page.route("**/api/sessions", (route) =>
    route.request().method() === "POST" ? route.abort() : route.fallback(),
  );
  const sent = page.waitForRequest(
    (r) => r.method() === "POST" && new URL(r.url()).pathname === "/api/sessions",
  );
  await page.getByRole("button", { name: "Start all rounds" }).click();
  expect((await sent).postDataJSON()).toEqual({
    problem_ids: ["token-budget", "sample-sql"],
    mode: "text",
    job_level: "mid",
  });
  await expect(page.getByRole("alert")).toHaveText("The server could not be reached.");
});
