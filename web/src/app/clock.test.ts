import { describe, expect, it } from "vitest";

import { elapsedNow, formatClock, timerView } from "./clock";
import { makeState } from "../test/fixtures";

describe("timer", () => {
  it("adds the time since the state was read to the server's clock", () => {
    expect(elapsedNow(makeState({ elapsed_ms: 10_000 }), 2_500)).toBe(12_500);
  });

  it("stops the clock after the end", () => {
    expect(elapsedNow(makeState({ elapsed_ms: 10_000, ended: true }), 2_500)).toBe(10_000);
  });

  const MIN = 60_000;
  const state = makeState({ session_ends_ms: 45 * MIN });

  it("gives the time left in the interview, and is not ending at 6:00", () => {
    expect(timerView(state, 39 * MIN)).toEqual({ leftMs: 6 * MIN, ending: false });
  });

  it("is ending from 5:00 down to 0:00, and never goes below zero", () => {
    expect(timerView(state, 40 * MIN)).toEqual({ leftMs: 5 * MIN, ending: true });
    expect(timerView(state, 45 * MIN)).toEqual({ leftMs: 0, ending: true });
    expect(timerView(state, 46 * MIN)).toEqual({ leftMs: 0, ending: true });
  });

  it("is not ending once the interview is over", () => {
    const over = makeState({ ended: true, stage_ends_ms: null, session_ends_ms: null });
    expect(timerView(over, 40 * MIN)).toEqual({ leftMs: null, ending: false });
  });

  it("formats minutes and seconds, rounding up", () => {
    expect(formatClock(360_000)).toBe("06:00");
    expect(formatClock(59_001)).toBe("01:00");
    expect(formatClock(999)).toBe("00:01");
    expect(formatClock(0)).toBe("00:00");
    expect(formatClock(-5_000)).toBe("00:05");
  });
});
