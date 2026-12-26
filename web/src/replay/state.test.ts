import { describe, expect, it } from "vitest";

import type { EventBody, LogEvent } from "../api/schemas";
import { buildReplay, describeEvent, seqFrom, timeline } from "./state";

let seq = 0;
const ev = (event: EventBody): LogEvent => ({ seq: ++seq, event });

seq = 0;
const LOG: LogEvent[] = [
  ev({ kind: "phase_entered", at_ms: 0, phase: "clarify", reason: "start" }),
  ev({
    kind: "turn",
    at_ms: 1,
    speaker: "candidate",
    text: "Can messages be pinned?",
    source: "typed",
    corrects: null,
  }),
  ev({
    kind: "turn",
    at_ms: 2,
    speaker: "interviewer",
    text: "Yes.",
    source: "typed",
    corrects: null,
  }),
  ev({ kind: "code_snapshot", at_ms: 3, language: "python", code: "def f(): pass\n" }),
  ev({
    kind: "test_run",
    at_ms: 4,
    suite: "visible",
    code_seq: 4,
    passed: 3,
    failed: 1,
    failures: ["test_a"],
    provenance: "browser",
    outcome: "ran",
  }),
  ev({ kind: "phase_entered", at_ms: 5, phase: "test", reason: "candidate" }),
  ev({ kind: "hint", at_ms: 6, level: 1, text: "Think about pairs." }),
  ev({ kind: "code_snapshot", at_ms: 7, language: "python", code: "def f(): return 1\n" }),
  ev({ kind: "diagram", at_ms: 8, scene: { type: "excalidraw", elements: [] } }),
  ev({ kind: "integrity_signal", at_ms: 9, signal: "paste", chars: 12, duration_ms: null }),
  ev({ kind: "session_ended", at_ms: 10, reason: "candidate" }),
];

describe("buildReplay", () => {
  it("gives the state at each point equal to the state rebuilt from the log up to that seq", () => {
    const replay = buildReplay(LOG);
    for (const e of LOG) {
      const upTo = buildReplay(LOG.filter((x) => x.seq <= e.seq));
      expect(replay.at(e.seq)).toEqual(upTo.at(e.seq));
    }
  });

  it("holds the latest code, the test runs, the hints and the drawing up to the point", () => {
    const replay = buildReplay(LOG);
    const early = replay.at(5);
    expect(early?.code).toEqual({ seq: 4, code: "def f(): pass\n" });
    expect(early?.testRuns.map((r) => r.seq)).toEqual([5]);
    expect(early?.hints).toEqual([]);
    expect(early?.diagram).toBeNull();
    expect(early?.ended).toBe(false);

    const late = replay.at(11);
    expect(late?.code).toEqual({ seq: 8, code: "def f(): return 1\n" });
    expect(late?.hints.map((h) => h.seq)).toEqual([7]);
    expect(late?.diagram?.seq).toBe(9);
    expect(late?.ended).toBe(true);
  });

  it("knows no state for a seq that is not in the log", () => {
    const replay = buildReplay(LOG);
    expect(replay.at(0)).toBeNull();
    expect(replay.at(99)).toBeNull();
    expect(replay.has(4)).toBe(true);
    expect(replay.has(99)).toBe(false);
  });

  it("jumps through 1,000 events quickly", () => {
    seq = 0;
    const big = Array.from({ length: 1000 }, (_, i) =>
      ev({ kind: "code_snapshot", at_ms: i, language: "python", code: `x = ${String(i)}\n` }),
    );
    const replay = buildReplay(big);
    const started = performance.now();
    for (let n = 1; n <= 1000; n += 7) replay.at(n);
    expect(performance.now() - started).toBeLessThan(50);
    expect(replay.at(500)?.code?.code).toBe("x = 499\n");
  });
});

describe("describeEvent", () => {
  it("names each kind of event in plain words", () => {
    const words = timeline(LOG).map((e) => describeEvent(e.event));
    expect(words).toEqual([
      "You: Can messages be pinned?",
      "Interviewer: Yes.",
      "Code saved",
      "Visible tests: 3 passed, 1 failed",
      "Hint 1: Think about pairs.",
      "Code saved",
      "Drawing saved",
      "Pasted 12 characters",
      "The interview ended",
    ]);
  });
});

describe("a correction in the replay", () => {
  it("shows the original turn as it was and the correction as its own line", () => {
    const spoken = (seq: number, text: string, corrects: number | null) => ({
      seq,
      event: {
        kind: "turn" as const,
        at_ms: seq * 1000,
        speaker: "candidate" as const,
        text,
        source: "speech" as const,
        corrects,
      },
    });
    const words = timeline([
      spoken(2, "to million cases", null),
      spoken(5, "two million cases", 2),
    ]).map((e) => describeEvent(e.event));
    expect(words).toEqual(["You: to million cases", "You, correcting event 2: two million cases"]);
  });
});

describe("seqFrom", () => {
  it("reads ?seq=N, and tells a missing seq from one that is not a number", () => {
    expect(seqFrom("?session=s1&seq=12")).toBe(12);
    expect(seqFrom("?session=s1")).toBeNull();
    expect(seqFrom("?session=s1&seq=abc")).toBe("invalid");
    expect(seqFrom("?session=s1&seq=-3")).toBe("invalid");
  });
});
