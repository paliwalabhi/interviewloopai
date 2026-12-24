import { expect, type Page, test } from "@playwright/test";

import {
  API,
  endAndEvaluate,
  fakeConfig,
  onRealServer,
  readLog,
  say,
  setCode,
  start,
} from "./helpers.ts";

const CODING = "Fit messages into a token budget";
const DESIGN = "Support agents sharing one customer case";

test.skip(onRealServer, "the scorecard comes from the fake server's scoring");

test.beforeEach(async ({ request }) => {
  await fakeConfig(request, {
    reply_mode: "checked",
    scoring: "evaluated",
    scoring_delay_ms: 500,
  });
});

/** Opens each quote on the scorecard and checks that the replay marks the event holding it. */
async function everyQuoteOpensItsEvent(page: Page): Promise<number> {
  const card = page.getByTestId("scorecard");
  await expect(card.locator(".scorecard-body")).toHaveAttribute("data-status", "evaluated", {
    timeout: 15_000,
  });
  const sessionUrl = page.url();
  const quotes = await card.locator("a.quote").evaluateAll((links) =>
    links.map((a) => ({
      seq: a.getAttribute("data-seq") ?? "",
      text: a.textContent.replace(/^“|”$/g, ""),
    })),
  );
  expect(quotes.length).toBeGreaterThan(0);
  await card.getByRole("button", { name: "Open all" }).click();
  for (const [i, quote] of quotes.entries()) {
    await page.getByTestId("scorecard").locator("a.quote").nth(i).click();
    const marked = page.locator(`#event-${quote.seq}`);
    await expect(marked).toHaveAttribute("aria-current", "true");
    await expect(marked).toContainText(quote.text);
    await expect(marked).toBeInViewport();
    await page.goto(sessionUrl);
  }
  return quotes.length;
}

test("a coding session replays, and every quote on its scorecard opens its event", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await start(page, CODING);
  await say(page, "Can a pinned message be dropped?");
  await expect(page.getByRole("log", { name: "Conversation" })).toContainText("Go on.");
  await setCode(page, "def fit_messages(messages, budget, count_tokens):\n    return []\n");
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByTestId("test-result")).toHaveAttribute("data-failed", /\d+/, {
    timeout: 30_000,
  });
  await say(page, "I keep the newest messages first.");
  await expect(
    page.getByRole("log", { name: "Conversation" }).locator('[data-role="interviewer"]'),
  ).toHaveCount(2);
  await endAndEvaluate(page);

  const opened = await everyQuoteOpensItsEvent(page);
  console.log(`Coding session: ${opened} quotes each opened their event`);

  // At the test run, the replay shows the code it ran on and the run itself.
  const log = await readLog(request, page);
  const run = log.find((e) => e.event.kind === "test_run");
  expect(run).toBeDefined();
  await page.getByRole("link", { name: "Replay the interview" }).click();
  await page.locator(`#event-${String(run?.seq)} a`).click();
  const state = page.getByTestId("replay-state");
  await expect(state).toHaveAttribute("data-seq", String(run?.seq));
  await expect(page.getByTestId("replay-code")).toContainText("return []");
  await expect(state).toContainText("Visible tests on the code of event");
});

test("a design session replays with its drawing, and every quote opens its event", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await start(page, DESIGN);
  await say(page, "What peak load should I plan for?");
  await expect(page.getByRole("log", { name: "Conversation" })).toContainText("Go on.");
  const id = new URL(page.url()).searchParams.get("session") ?? "";
  const scene = {
    type: "excalidraw",
    version: 2,
    elements: [{ id: "a", type: "rectangle", x: 0, y: 0, width: 120, height: 60, version: 1 }],
    appState: {},
    files: {},
  };
  expect(
    (await request.post(`${API}/api/sessions/${id}/diagram`, { data: { scene } })).status(),
  ).toBe(201);
  await say(page, "Each case gets a version number.");
  await expect(
    page.getByRole("log", { name: "Conversation" }).locator('[data-role="interviewer"]'),
  ).toHaveCount(2);
  await endAndEvaluate(page);

  const opened = await everyQuoteOpensItsEvent(page);
  console.log(`Design session: ${opened} quotes each opened their event`);

  const drawing = (await readLog(request, page)).find((e) => e.event.kind === "diagram");
  await page.getByRole("link", { name: "Replay the interview" }).click();
  await page.locator(`#event-${String(drawing?.seq)} a`).click();
  await expect(page.getByRole("region", { name: "Drawing at this point" })).toBeVisible();
  await expect(page.locator(".replay-board canvas").first()).toBeVisible({ timeout: 30_000 });
});

test("an event that is not in the log shows a message, not an error page", async ({ page }) => {
  await start(page, DESIGN);
  const id = new URL(page.url()).searchParams.get("session") ?? "";
  await page.goto(`/?session=${id}&seq=9999`);
  await expect(page.getByRole("status")).toHaveText("There is no event 9999 in this interview.");
  await expect(page.getByRole("list", { name: "Timeline" })).toBeVisible();
  await page.goto(`/?session=${id}&seq=abc`);
  await expect(page.getByRole("status")).toHaveText("That link does not name an event.");
});

test("a session of 1,000 events opens, and a jump to any point takes under 200 ms", async ({
  page,
  request,
}) => {
  test.setTimeout(180_000);
  const created = await request.post(`${API}/api/sessions`, {
    data: { problem_id: "token-budget" },
  });
  const id = ((await created.json()) as { session_id: string }).session_id;
  for (let i = 0; i < 998; i++) {
    const saved = await request.post(`${API}/api/sessions/${id}/code`, {
      data: { code: `x = ${String(i)}\n`, language: "python" },
    });
    expect(saved.status()).toBe(201);
  }
  await request.post(`${API}/api/sessions/${id}/end`);
  const total = (await readLogById(request, id)).length;
  expect(total).toBeGreaterThanOrEqual(1000);

  const opened = Date.now();
  // Event 1 is the stage entry, which the replay does not list.
  await page.goto(`/?session=${id}&seq=2`);
  await expect(page.locator("#event-2")).toHaveAttribute("aria-current", "true");
  await expect(page.locator("#event-1")).toHaveCount(0);
  console.log(`Replay of ${total} events opened in ${Date.now() - opened} ms`);

  const times: number[] = [];
  for (const target of [900, 250, 999, 2]) {
    await page.locator(`#event-${String(target)} a`).click();
    const replay = page.getByTestId("replay");
    await expect(page.getByTestId("replay-state")).toHaveAttribute("data-seq", String(target));
    await expect(replay).toHaveAttribute("data-jump-ms", /\d+/);
    times.push(Number(await replay.getAttribute("data-jump-ms")));
    await expect(page.getByTestId("replay-code")).toContainText(`x = ${String(target - 2)}`);
  }
  console.log(`Jumps in a ${total} event replay took ${times.join(", ")} ms`);
  for (const ms of times) expect(ms).toBeLessThan(200);
});

async function readLogById(request: Parameters<typeof readLog>[0], id: string): Promise<unknown[]> {
  const response = await request.get(`${API}/api/sessions/${id}/events`);
  return ((await response.json()) as { events: unknown[] }).events;
}
