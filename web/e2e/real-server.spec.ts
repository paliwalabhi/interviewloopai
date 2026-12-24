// These two tests run against the real server with a scripted model (tools/e2e_server.py), not
// the fake in fake-server.ts. They skip unless E2E_API_URL is set. Start the server with
// `uv run python tools/e2e_server.py --port 8770 --test-routes`, then run
// `E2E_API_URL=http://127.0.0.1:8770 npx playwright test real-server`.
import { expect, type Page, test } from "@playwright/test";

import { API, endAndEvaluate, onRealServer, readLog, say, setCode, start } from "./helpers.ts";

const CODING = "Fit messages into a token budget";
const DESIGN = "Support agents sharing one customer case";

test.skip(!onRealServer, "needs the scripted real server (tools/e2e_server.py)");

function interviewerTurns(page: Page) {
  return page.getByRole("log", { name: "Conversation" }).locator('[data-role="interviewer"]');
}

/** Ends the interview, waits for the scorecard and opens every quote in the replay. */
async function readScorecardAndOpenQuotes(page: Page): Promise<number> {
  await endAndEvaluate(page);
  const card = page.getByTestId("scorecard");
  await expect(card.locator(".scorecard-body")).toHaveAttribute("data-status", "evaluated", {
    timeout: 30_000,
  });
  await expect(card).toContainText("not yet validated against human interviewers");

  const sessionUrl = page.url();
  const seqs = await card
    .locator("a.quote")
    .evaluateAll((links) => links.map((a) => a.getAttribute("data-seq") ?? ""));
  expect(seqs.length).toBeGreaterThan(0);
  await card.getByRole("button", { name: "Open all" }).click();
  for (const [i, seq] of seqs.entries()) {
    // The server's own tests check that each quote is in the event it names.
    await page.getByTestId("scorecard").locator("a.quote").nth(i).click();
    await expect(page.locator(`#event-${seq}`)).toHaveAttribute("aria-current", "true");
    await page.goto(sessionUrl);
    await expect(page.getByTestId("scorecard")).toBeVisible();
  }
  return seqs.length;
}

test("a whole coding interview on the real server ends in a scorecard whose quotes open events", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await start(page, CODING);
  await say(page, "Can a pinned message be dropped?");
  await expect(interviewerTurns(page)).toHaveCount(1);

  await setCode(page, "def fit_messages(messages, budget, count_tokens):\n    return []\n");
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByTestId("test-result")).toHaveAttribute("data-failed", /\d+/, {
    timeout: 60_000,
  });

  await say(page, "Can I get a hint? I do not know where to start.");
  await expect(
    page.getByRole("log", { name: "Conversation" }).locator('[data-role="hint"]'),
  ).toHaveCount(1);

  // The paste is recorded and shown, never scored.
  const log = await readLog(request, page);
  expect(log.some((e) => e.event.kind === "integrity_signal")).toBe(true);

  const opened = await readScorecardAndOpenQuotes(page);
  console.log(`Coding session on the real server: ${opened} quotes each opened their event`);
});

test("a whole design interview on the real server offers a hint after quiet time and ends in a scorecard", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await start(page, DESIGN);
  const conversation = page.getByRole("log", { name: "Conversation" });
  await say(page, "How many cases a day, and who edits one?");
  await expect(interviewerTurns(page)).toHaveCount(1);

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

  // Quiet time passes on the server's clock. The page's nudge then writes one offer.
  const moved = await request.post(`${API}/__test/advance`, { data: { minutes: 8 } });
  expect(moved.ok()).toBe(true);
  await expect(conversation.locator('[data-role="hint_offer"]')).toHaveCount(1, {
    timeout: 30_000,
  });
  await say(page, "Yes please");
  await expect(conversation.locator('[data-role="hint"]')).toHaveCount(1, { timeout: 30_000 });

  await say(page, "About 0.8 cases a second, so a queue and a worker pool.");
  const opened = await readScorecardAndOpenQuotes(page);
  console.log(`Design session on the real server: ${opened} quotes each opened their event`);
});
