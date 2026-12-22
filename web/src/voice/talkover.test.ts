import { describe, expect, it } from "vitest";

import { CUT_IN_GRACE_MS, rms, SPEECH_LEVEL, TALK_OVER_MS, TalkOver } from "./talkover";

const LOUD = SPEECH_LEVEL * 4;
const QUIET = SPEECH_LEVEL / 10;
const STEP = 20;

function feed(detector: TalkOver, level: number, ms: number, kind = "reply", playedMs = 5_000) {
  const results: boolean[] = [];
  for (let t = 0; t < ms; t += STEP) results.push(detector.feed(level, STEP, { kind, playedMs }));
  return results;
}

describe("talking over the interviewer", () => {
  it("measures a frame's level as its root mean square", () => {
    expect(rms(Float32Array.from([0.5, -0.5, 0.5, -0.5]))).toBeCloseTo(0.5);
  });

  it("stops the line after 300 ms of speech over it, and not before", () => {
    expect(TALK_OVER_MS).toBe(300);
    const results = feed(new TalkOver(), LOUD, TALK_OVER_MS);
    expect(results.slice(0, -1).every((r) => !r)).toBe(true);
    expect(results.at(-1)).toBe(true);
  });

  it("says how loud the sound that stopped the line was", () => {
    const detector = new TalkOver();
    feed(detector, LOUD * 3, 100);
    feed(detector, QUIET, 100);
    feed(detector, LOUD, TALK_OVER_MS);
    expect(detector.level).toBeCloseTo(LOUD);
  });

  it("starts counting again after a gap of silence", () => {
    const detector = new TalkOver();
    feed(detector, LOUD, 200);
    feed(detector, QUIET, 200);
    expect(feed(detector, LOUD, 200).some((r) => r)).toBe(false);
  });

  it("never stops a cut-in in its first 3 s", () => {
    expect(CUT_IN_GRACE_MS).toBe(3_000);
    const detector = new TalkOver();
    expect(feed(detector, LOUD, 1_000, "cut_in", 1_000).some((r) => r)).toBe(false);
    expect(feed(detector, LOUD, TALK_OVER_MS, "cut_in", 3_100).at(-1)).toBe(true);
  });

  it("counts nothing while no line plays", () => {
    const detector = new TalkOver();
    for (let t = 0; t < 1_000; t += STEP) expect(detector.feed(LOUD, STEP, null)).toBe(false);
  });
});
