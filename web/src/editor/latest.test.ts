import { describe, expect, it } from "vitest";

import { latestSnapshot } from "./latest";
import { turn } from "../test/fixtures";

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
