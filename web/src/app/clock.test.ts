import { describe, expect, it } from "vitest";

import { elapsedNow, enteredStages, formatClock, nextStage, stageViews, timerView } from "./clock";
import { designProblem, makeState, phase } from "../test/fixtures";

describe("stageViews", () => {
  it("marks the current stage, the done ones and the ones to come", () => {
    const state = makeState({ stage: "estimation" });
    const entered = enteredStages([phase(1, "requirements"), phase(5, "estimation")]);
    expect(stageViews(designProblem, state, entered).map((s) => s.status)).toEqual([
      "done",
      "current",
      "upcoming",
    ]);
  });

  it("after the end, marks stages never entered as not reached", () => {
    const state = makeState({ stage: null, stage_ends_ms: null, ended: true });
    const entered = enteredStages([phase(1, "requirements")]);
    expect(stageViews(designProblem, state, entered).map((s) => s.status)).toEqual([
      "done",
      "not_reached",
      "not_reached",
    ]);
  });
});

describe("timer", () => {
  it("adds the time since the state was read to the server's clock", () => {
    expect(elapsedNow(makeState({ elapsed_ms: 10_000 }), 2_500)).toBe(12_500);
  });

  it("stops the clock after the end", () => {
    expect(elapsedNow(makeState({ elapsed_ms: 10_000, ended: true }), 2_500)).toBe(10_000);
  });

  it("gives the time left in the stage and in the interview", () => {
    expect(timerView(makeState(), 60_000)).toEqual({
      stageLeftMs: 360_000,
      totalLeftMs: 1_500_000,
    });
  });

  it("goes negative past the deadline", () => {
    expect(timerView(makeState(), 425_000).stageLeftMs).toBe(-5_000);
  });

  it("formats minutes and seconds, rounding up", () => {
    expect(formatClock(360_000)).toBe("06:00");
    expect(formatClock(59_001)).toBe("01:00");
    expect(formatClock(999)).toBe("00:01");
    expect(formatClock(0)).toBe("00:00");
    expect(formatClock(-5_000)).toBe("00:05");
  });
});

describe("nextStage", () => {
  it("is the stage after the current one", () => {
    expect(nextStage(designProblem, makeState())).toBe("estimation");
  });

  it("is null in the last stage and after the end", () => {
    expect(nextStage(designProblem, makeState({ stage: "architecture" }))).toBeNull();
    expect(nextStage(designProblem, makeState({ ended: true }))).toBeNull();
  });
});
