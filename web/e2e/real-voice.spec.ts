// A spoken interview in Chromium with a fake microphone, against the real server with scripted
// speech (tools/e2e_server.py). Each burst of sound in the fake microphone's file is heard as the
// server's next scripted line. Skips unless E2E_API_URL is set, as real-server.spec.ts does. The
// server must keep real time (no --test-routes), because turn-taking runs on its clock.
import { writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import {
  AI_ROLE,
  chooseRole,
  endAndEvaluate,
  endInterview,
  onRealServer,
  readLog,
} from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
const RATE = 48_000;

/** 1.5 s of a voice-like sound (a gliding pitch at four syllables a second), then 4.5 s quiet. */
function fakeMicrophone(): string {
  const loud = 1.5 * RATE;
  const total = 6 * RATE;
  const data = Buffer.alloc(44 + total * 2);
  data.write("RIFF", 0);
  data.writeUInt32LE(36 + total * 2, 4);
  data.write("WAVEfmt ", 8);
  data.writeUInt32LE(16, 16);
  data.writeUInt16LE(1, 20);
  data.writeUInt16LE(1, 22);
  data.writeUInt32LE(RATE, 24);
  data.writeUInt32LE(RATE * 2, 28);
  data.writeUInt16LE(2, 32);
  data.writeUInt16LE(16, 34);
  data.write("data", 36);
  data.writeUInt32LE(total * 2, 40);
  let phase = 0;
  for (let i = 0; i < total; i += 1) {
    let sample = 0;
    if (i < loud) {
      const t = i / RATE;
      phase += (2 * Math.PI * (140 + 60 * Math.sin(2 * Math.PI * 0.7 * t))) / RATE;
      const syllable = 0.5 + 0.5 * Math.sin(2 * Math.PI * 4 * t);
      sample =
        0.45 *
        syllable *
        (Math.sin(phase) + 0.5 * Math.sin(2 * phase) + 0.25 * Math.sin(3 * phase));
    }
    data.writeInt16LE(Math.round(Math.max(-1, Math.min(1, sample)) * 32767), 44 + i * 2);
  }
  const path = join(tmpdir(), "interviewloop-fake-microphone.wav");
  writeFileSync(path, data);
  return path;
}

test.skip(!onRealServer, "needs the scripted real server (tools/e2e_server.py)");

// Each answer takes a burst of sound, a pause and a reply: several seconds of real time.
test.setTimeout(120_000);

test.use({
  permissions: ["microphone"],
  launchOptions: {
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${fakeMicrophone()}`,
      "--autoplay-policy=no-user-gesture-required",
    ],
  },
});

async function startSpoken(page: Page): Promise<void> {
  await chooseRole(page, AI_ROLE);
  const problem = page.getByRole("listitem").filter({ hasText: DESIGN });
  await problem.getByRole("button", { name: "Spoken interview" }).click();
  const notice = problem.getByRole("region", { name: "Before you speak" });
  await expect(notice).toContainText("Google uses your audio to improve its products");
  await expect(notice).toContainText("Use headphones");
  await expect(notice).toContainText("This app does not store your audio.");
  await notice.getByRole("button", { name: "Begin speaking" }).click();
  await expect(page.getByRole("heading", { name: DESIGN })).toBeVisible();
  // The work leads: the transcript stays closed until asked for.
  await expect(page.getByLabel("Your message")).toBeHidden();
  await page.getByRole("button", { name: "Transcript" }).click();
  await expect(page.getByLabel("Your message")).toBeVisible();
}

function voiceStatus(page: Page) {
  return page.getByRole("region", { name: "Voice" }).getByRole("status");
}

function turns(page: Page, role: "candidate" | "interviewer") {
  return page.getByRole("log", { name: "Conversation" }).locator(`[data-role="${role}"]`);
}

test("a spoken interview runs with no button pressed between Start and End", async ({
  page,
  request,
}) => {
  await startSpoken(page);
  await expect(voiceStatus(page)).toHaveText("Listening", { timeout: 15_000 });
  // Two answers heard and two replies spoken and written, with nothing pressed.
  await expect(turns(page, "interviewer")).toHaveCount(2, { timeout: 45_000 });
  await expect(turns(page, "candidate").first()).toContainText("Several agents share one case");
  // The words being heard stay on screen with the transcript open.
  await expect(page.getByRole("list", { name: "Captions" })).toBeVisible();
  const said = await turns(page, "interviewer").last().locator(".message-text").innerText();
  await page.getByRole("button", { name: "Transcript" }).click();
  await expect(page.getByRole("region", { name: "Voice" })).toContainText(said);
  await page.getByRole("button", { name: "Transcript" }).click();

  // Each line started playing soon after its say frame.
  const starts = await page.evaluate(() => {
    const marks = performance.getEntriesByType("mark");
    const at = (name: string) => marks.find((m) => m.name === name)?.startTime;
    return marks
      .filter((m) => m.name.startsWith("voice-say-"))
      .map((m) => {
        const play = at(m.name.replace("voice-say-", "voice-play-"));
        return play === undefined ? null : play - m.startTime;
      });
  });
  expect(starts.length).toBeGreaterThan(0);
  for (const ms of starts) expect(ms).not.toBeNull();
  for (const ms of starts) expect(ms ?? Infinity).toBeLessThan(500);

  await endInterview(page);
  await expect(page.getByText("The interview is over.").first()).toBeVisible();
  await expect(voiceStatus(page)).toHaveText("Off");

  const log = await readLog(request, page);
  const spoken = log.filter((e) => e.event.kind === "turn" && e.event.source === "speech");
  const replies = log.filter((e) => e.event.kind === "turn" && e.event.speaker === "interviewer");
  expect(spoken.length).toBeGreaterThanOrEqual(2);
  expect(replies.length).toBeGreaterThanOrEqual(2);
});

test("a spoken turn is corrected by clicking it, and typing still works", async ({
  page,
  request,
}) => {
  await startSpoken(page);
  const first = turns(page, "candidate").first();
  await expect(first).toContainText("Several agents", { timeout: 30_000 });
  await first.getByRole("button").click();
  const box = page.getByLabel("Correct what was heard");
  await box.fill("Several agents share one case, and refunds move money.");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(turns(page, "candidate").first()).toContainText(
    "Several agents share one case, and refunds move money.",
  );

  await page.getByLabel("Your message").fill("I will type this one.");
  await page.getByLabel("Your message").press("Enter");
  await expect(turns(page, "candidate").filter({ hasText: "I will type this one." })).toHaveCount(
    1,
  );

  const log = await readLog(request, page);
  expect(
    log.some(
      (e) => e.event.kind === "turn" && e.event.corrects !== null && e.event.corrects !== undefined,
    ),
  ).toBe(true);
  expect(log.some((e) => e.event.kind === "turn" && e.event.source === "typed")).toBe(true);
});

test("a term fixed in a spoken interview is quoted with a mark, and the replay shows both", async ({
  page,
}) => {
  await startSpoken(page);
  const first = turns(page, "candidate").first();
  await expect(first).toContainText("Several agents", { timeout: 30_000 });
  await first.getByRole("button").click();
  // The scripted scorer quotes the first words of a turn, so the fix keeps them.
  await page
    .getByLabel("Correct what was heard")
    .fill("Several agents share one case, and refunds move real money through the ledger.");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(first).toContainText("through the ledger");

  await endAndEvaluate(page);
  const card = page.getByTestId("scorecard");
  await expect(card.locator(".scorecard-body")).toHaveAttribute("data-status", "evaluated", {
    timeout: 30_000,
  });
  const marked = card.locator('[data-corrected="true"]');
  await expect(marked.first()).toContainText("corrected during the interview");

  await page.getByRole("link", { name: "Replay the interview" }).click();
  // Each line of the replay starts with its event's seq.
  await expect(page.getByText(/^\d+ You, correcting event \d+: Several agents/)).toBeVisible();
  await expect(
    page.getByText(/^\d+ You: Several agents share one case, and refunds move real money\.$/),
  ).toBeVisible();
});
