// Phase 3, V6 hand-back: end of the candidate's speech to the first sound of the reply, on real
// keys. Skips unless VOICE_DELAY_WAV and E2E_API_URL are set, so CI never runs it.
//
//   uv run python tools/live_checks/candidate_audio.py --max-usd 0.50
//   INTERVIEWLOOP_VOICE_ORIGINS=http://127.0.0.1:4173 uv run interviewloop serve --db /tmp/v.db
//   cd web && VOICE_DELAY_WAV=../check-runs/live/candidate.wav E2E_API_URL=http://127.0.0.1:8000 \
//     npx playwright test voice-delay
//
// An utterance with no reply before the next one counts as an endless delay.
import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { AI_ROLE, chooseRole } from "./helpers.ts";

const wav = process.env.VOICE_DELAY_WAV;
const turns = Number(process.env.VOICE_DELAY_TURNS ?? 20);
const MEDIAN_BAR_MS = 3_500;
const P90_BAR_MS = 5_000;
/** Quiet this long ends an utterance. The file leaves far more than this between answers. */
const UTTERANCE_GAP_MS = 4_000;

test.skip(!wav || !process.env.E2E_API_URL, "needs real keys and a recording: see the top");
test.setTimeout(turns * 40_000);

test.use({
  permissions: ["microphone"],
  launchOptions: {
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${resolve(wav ?? "missing.wav")}`,
      "--autoplay-policy=no-user-gesture-required",
    ],
  },
});

test("the reply starts soon after the candidate stops speaking", async ({ page }) => {
  // Every microphone frame goes over the voice socket, so the loud ones show when speech ended.
  await page.addInitScript(() => {
    // eslint-disable-next-line @typescript-eslint/unbound-method -- called with its socket below
    const send = WebSocket.prototype.send;
    WebSocket.prototype.send = function (data) {
      if (data instanceof ArrayBuffer) {
        const samples = new Int16Array(data);
        let sum = 0;
        for (const s of samples) sum += (s / 32768) ** 2;
        if (Math.sqrt(sum / Math.max(1, samples.length)) > 0.02) performance.mark("voice-loud");
      }
      send.call(this, data);
    };
  });

  await chooseRole(page, AI_ROLE);
  const problem = page.getByRole("listitem").filter({ hasText: "Support agents sharing" });
  await problem.getByRole("button", { name: "Spoken interview" }).click();
  await problem.getByRole("button", { name: "Begin speaking" }).click();

  const marks = () =>
    page.evaluate(() =>
      performance
        .getEntriesByType("mark")
        .map((m) => ({ name: m.name, at: m.startTime }))
        .filter((m) => m.name === "voice-loud" || m.name.startsWith("voice-play-")),
    );
  const delays = async (): Promise<number[]> => {
    const all = await marks();
    const loud = all.filter((m) => m.name === "voice-loud").map((m) => m.at);
    const plays = all.filter((m) => m.name !== "voice-loud").map((m) => m.at);
    const ends = loud.filter((at, i) => (loud[i + 1] ?? Infinity) - at > UTTERANCE_GAP_MS);
    // The last utterance is over only once the gap after it has passed.
    const now = await page.evaluate(() => performance.now());
    return ends
      .filter((end) => now - end > UTTERANCE_GAP_MS * 2)
      .map((end) => {
        const next = loud.find((at) => at > end) ?? Infinity;
        const play = plays.find((at) => at > end && at < next);
        return play === undefined ? Infinity : play - end;
      });
  };
  await expect
    .poll(async () => (await delays()).length, { timeout: turns * 35_000, intervals: [2_000] })
    .toBeGreaterThanOrEqual(turns);

  const measured = (await delays()).slice(0, turns).sort((a, b) => a - b);
  const middle = (i: number) => measured[i] ?? Infinity;
  const half = (measured.length - 1) / 2;
  const median = (middle(Math.floor(half)) + middle(Math.ceil(half))) / 2;
  const p90 = measured[Math.ceil(measured.length * 0.9) - 1] ?? Infinity;
  const unanswered = measured.filter((d) => d === Infinity).length;
  console.log(
    `turns=${measured.length} median_ms=${median} p90_ms=${p90} unanswered=${unanswered}`,
  );
  console.log(`delays_ms=${measured.map((d) => Math.round(d)).join(",")}`);
  expect(median).toBeLessThan(MEDIAN_BAR_MS);
  expect(p90).toBeLessThan(P90_BAR_MS);
});
