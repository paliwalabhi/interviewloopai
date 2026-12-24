import { expect, type APIRequestContext, type Page } from "@playwright/test";

const FAKE = "http://127.0.0.1:8765";

/** The API the tests talk to directly, to read the log. */
export const API = process.env.E2E_API_URL ?? FAKE;

/** True when the tests run against a real server, which has no test-only routes. */
export const onRealServer = Boolean(process.env.E2E_API_URL);

export async function fakeConfig(
  request: APIRequestContext,
  config: {
    reply_mode?: string;
    hint_offer_minutes?: number;
    scoring?: "evaluated" | "failed" | "big" | "off";
    scoring_delay_ms?: number;
  },
): Promise<void> {
  const response = await request.post(`${FAKE}/__fake/config`, { data: config });
  expect(response.ok()).toBe(true);
}

export async function moveClock(request: APIRequestContext, page: Page, ms: number): Promise<void> {
  const id = new URL(page.url()).searchParams.get("session");
  const response = await request.post(`${FAKE}/__fake/sessions/${id ?? ""}/clock`, {
    data: { advance_ms: ms },
  });
  expect(response.ok()).toBe(true);
}

/** The role of the coding and design problems, on the fake server and the real one. */
export const AI_ROLE = "Senior Software Engineer (AI engineering)";

/** Opens the first page and chooses a role, and a level when the role asks for one, so the
 * page shows the role's interviews. */
export async function chooseRole(page: Page, role: string, level?: string): Promise<void> {
  await page.goto("/");
  await page.getByRole("button", { name: role, exact: true }).click();
  if (level !== undefined) await page.getByRole("button", { name: level, exact: true }).click();
  await expect(page.getByRole("heading", { name: "Choose an interview" })).toBeVisible();
}

export async function start(page: Page, title: string, role: string = AI_ROLE): Promise<void> {
  await chooseRole(page, role);
  await page
    .getByRole("listitem")
    .filter({ hasText: title })
    .getByRole("button", { name: "Start", exact: true })
    .click();
  await expect(page).toHaveURL(/\?session=[A-Za-z0-9_-]+$/);
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
}

/** Ends the interview, answering the question that asks first. */
export async function endInterview(page: Page): Promise<void> {
  await page.getByRole("button", { name: "End the interview" }).click();
  await page.getByRole("button", { name: "End now" }).click();
}

/** Ends the interview and asks for its scorecard. Ending alone scores nothing. */
export async function endAndEvaluate(page: Page): Promise<void> {
  await endInterview(page);
  await page.getByRole("button", { name: "Evaluate now" }).click();
}

/** Moves the session forward over the API, as the interviewer does when the talk moves on. */
export async function advanceTo(
  request: APIRequestContext,
  page: Page,
  stage: string,
): Promise<void> {
  const session = `${API}/api/sessions/${sessionId(page)}`;
  for (let i = 0; i < 10; i += 1) {
    const state = (await (await request.get(`${session}/state`)).json()) as { stage: string };
    if (state.stage === stage) return;
    const moved = await request.post(`${session}/advance`, { data: { from_stage: state.stage } });
    expect(moved.ok()).toBe(true);
  }
  throw new Error(`The session never reached ${stage}.`);
}

export async function say(page: Page, text: string): Promise<void> {
  const box = page.getByLabel("Your message");
  await box.fill(text);
  await box.press("Enter");
}

export function sessionId(page: Page): string {
  return new URL(page.url()).searchParams.get("session") ?? "";
}

interface LoggedEvent {
  seq: number;
  event: Record<string, unknown> & { kind: string };
}

/** The session's log, read straight from the API. */
export async function readLog(request: APIRequestContext, page: Page): Promise<LoggedEvent[]> {
  const response = await request.get(`${API}/api/sessions/${sessionId(page)}/events`);
  expect(response.ok()).toBe(true);
  return ((await response.json()) as { events: LoggedEvent[] }).events;
}

/** Replaces the editor's code with a paste, so Monaco keeps the indentation as it is. */
export async function setCode(page: Page, code: string): Promise<void> {
  await page.getByTestId("code-editor").locator(".view-lines").click();
  await page.keyboard.press("ControlOrMeta+A");
  await page.evaluate((text) => {
    const data = new DataTransfer();
    data.setData("text/plain", text);
    document.activeElement?.dispatchEvent(
      new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }),
    );
  }, code);
}
