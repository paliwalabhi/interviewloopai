import { describe, expect, it } from "vitest";

import { initialCode, latestSnapshot } from "./latest";
import { codingProblem, designProblem, turn } from "../test/fixtures";

describe("latestSnapshot", () => {
  it("finds the last code snapshot", () => {
    const events = [
      {
        seq: 1,
        event: { kind: "code_snapshot" as const, at_ms: 1, language: "python", code: "a" },
      },
      turn(2, "candidate", "hi"),
      {
        seq: 3,
        event: { kind: "code_snapshot" as const, at_ms: 3, language: "python", code: "b" },
      },
      turn(4, "interviewer", "Go on."),
    ];
    expect(latestSnapshot(events)).toEqual({ code: "b", seq: 3 });
  });

  it("is null before any snapshot", () => {
    expect(latestSnapshot([turn(1, "candidate", "hi")])).toBeNull();
  });
});

describe("initialCode", () => {
  const snapshot = {
    seq: 3,
    event: { kind: "code_snapshot" as const, at_ms: 3, language: "python", code: "mine" },
  };

  it("opens a new coding session on the starter code", () => {
    expect(initialCode(codingProblem, [turn(1, "candidate", "hi")])).toEqual({
      code: codingProblem.starter_code,
      seq: null,
    });
  });

  it("opens on the last snapshot once there is one", () => {
    expect(initialCode(codingProblem, [snapshot])).toEqual({ code: "mine", seq: 3 });
  });

  it("opens empty when the problem has no starter code", () => {
    expect(initialCode(designProblem, [])).toEqual({ code: "", seq: null });
  });
});
