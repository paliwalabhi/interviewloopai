import { describe, expect, it } from "vitest";

import { DecodeError, decode } from "./decode";
import {
  eventBodyDecoder,
  eventDecoder,
  frameDecoder,
  sessionDecoder,
  stateDecoder,
} from "./schemas";
import { designProblem, makeState } from "../test/fixtures";

describe("decoders", () => {
  it("accepts a state that follows the contract", () => {
    const state = makeState({ hint_offer_open: true });
    expect(decode(stateDecoder, state)).toEqual(state);
  });

  it("accepts null for the stage after the end", () => {
    const state = makeState({
      stage: null,
      stage_ends_ms: null,
      session_ends_ms: null,
      ended: true,
    });
    expect(decode(stateDecoder, state).stage).toBeNull();
  });

  it("names the field that is wrong", () => {
    const bad = { ...makeState(), elapsed_ms: "soon" };
    expect(() => decode(stateDecoder, bad)).toThrow(new DecodeError("elapsed_ms", "an integer"));
  });

  it("names a missing nested field with its path", () => {
    const bad = {
      session_id: "s",
      problem: { ...designProblem, stages: [{ id: "a", name: "A" }] },
      state: makeState(),
    };
    expect(() => decode(sessionDecoder, bad)).toThrow("problem.stages[0].minutes");
  });

  it("reads the starter code, and null for a design problem", () => {
    const session = (starter: unknown) => ({
      session_id: "s",
      problem: { ...designProblem, starter_code: starter },
      state: makeState(),
    });
    expect(decode(sessionDecoder, session("def f():\n    ...\n")).problem.starter_code).toBe(
      "def f():\n    ...\n",
    );
    expect(decode(sessionDecoder, session(null)).problem.starter_code).toBeNull();
    expect(() => decode(sessionDecoder, session(42))).toThrow("problem.starter_code");
  });

  it("reads the stage after which the hidden tests open", () => {
    const session = (stage: unknown) => ({
      session_id: "s",
      problem: { ...designProblem, hidden_tests_stage: stage },
      state: makeState(),
    });
    expect(decode(sessionDecoder, session("test")).problem.hidden_tests_stage).toBe("test");
    expect(decode(sessionDecoder, session(null)).problem.hidden_tests_stage).toBeNull();
  });

  it("reads the packages a problem loads, none when the server sends none", () => {
    const session = (problem: Record<string, unknown>) => ({
      session_id: "s",
      problem,
      state: makeState(),
    });
    expect(
      decode(sessionDecoder, session({ ...designProblem, packages: ["duckdb"] })).problem.packages,
    ).toEqual(["duckdb"]);
    expect(decode(sessionDecoder, session({ ...designProblem })).problem.packages).toEqual([]);
    expect(() => decode(sessionDecoder, session({ ...designProblem, packages: [1] }))).toThrow(
      "problem.packages[0]",
    );
  });

  it("reads an SQL problem with its tables, and no tables for other problems", () => {
    const session = (problem: Record<string, unknown>) => ({
      session_id: "s",
      problem,
      state: makeState(),
    });
    const sql = decode(
      sessionDecoder,
      session({ ...designProblem, interview_type: "sql", data_sql: "create table t (a int);" }),
    ).problem;
    expect([sql.interview_type, sql.data_sql]).toEqual(["sql", "create table t (a int);"]);
    expect(decode(sessionDecoder, session({ ...designProblem })).problem.data_sql).toBeNull();
  });

  it("refuses an event kind the log does not have", () => {
    expect(() => decode(eventDecoder, { seq: 1, event: { kind: "score", at_ms: 0 } })).toThrow(
      "event.kind",
    );
  });

  it("reads a test run from before runs had an outcome as one that ran", () => {
    const run = {
      kind: "test_run",
      at_ms: 1,
      suite: "hidden",
      code_seq: 2,
      passed: 3,
      failed: 1,
      failures: ["t"],
      provenance: "browser",
    };
    expect(decode(eventBodyDecoder, run)).toEqual({ ...run, outcome: "ran" });
    const stopped = { ...run, outcome: "timeout" };
    expect(decode(eventBodyDecoder, stopped)).toEqual(stopped);
  });

  it("parses each event kind", () => {
    const events = [
      { kind: "turn", at_ms: 1, speaker: "candidate", text: "hi" },
      { kind: "code_snapshot", at_ms: 1, language: "python", code: "x = 1" },
      {
        kind: "test_run",
        at_ms: 1,
        suite: "visible",
        code_seq: 2,
        passed: 3,
        failed: 1,
        failures: ["t"],
        provenance: "browser",
      },
      { kind: "diagram", at_ms: 1, scene: { elements: [] } },
      { kind: "hint", at_ms: 1, level: 1, text: "h" },
      { kind: "phase_entered", at_ms: 0, phase: "requirements", reason: null },
      { kind: "session_ended", at_ms: 1, reason: "candidate" },
      { kind: "probe", at_ms: 1, topic: "hint_offer", text: "Would you like a hint?" },
      { kind: "stated_number", at_ms: 1, label: "qps", value: 5.5, unit: "per second" },
      { kind: "integrity_signal", at_ms: 1, signal: "paste", chars: 40, duration_ms: null },
    ];
    for (const [i, event] of events.entries()) {
      expect(decode(eventDecoder, { seq: i + 1, event }).event.kind).toBe(event.kind);
    }
  });

  it("reads a stage the interviewer recorded", () => {
    const e = decode(eventDecoder, {
      seq: 2,
      event: { kind: "phase_entered", at_ms: 5, phase: "b", reason: "interviewer" },
    });
    expect(e.event.kind).toBe("phase_entered");
  });

  it("treats an old phase_entered with no reason as null", () => {
    const e = decode(eventDecoder, {
      seq: 1,
      event: { kind: "phase_entered", at_ms: 0, phase: "a" },
    });
    expect(e.event).toEqual({ kind: "phase_entered", at_ms: 0, phase: "a", reason: null });
  });

  it("tells frames apart by type", () => {
    expect(decode(frameDecoder, { type: "delta", text: "Go " })).toEqual({
      type: "delta",
      text: "Go ",
    });
    expect(() => decode(frameDecoder, { type: "surprise" })).toThrow("type");
  });

  it("reads a turn's source and correction, which older servers leave out", () => {
    const plain = decode(eventDecoder, {
      seq: 2,
      event: { kind: "turn", at_ms: 1, speaker: "candidate", text: "hi" },
    });
    expect(plain.event).toMatchObject({ source: "typed", corrects: null });
    const fixed = decode(eventDecoder, {
      seq: 3,
      event: {
        kind: "turn",
        at_ms: 2,
        speaker: "candidate",
        text: "hi",
        source: "typed",
        corrects: 2,
      },
    });
    expect(fixed.event).toMatchObject({ corrects: 2 });
    expect(() =>
      decode(eventDecoder, {
        seq: 3,
        event: { kind: "turn", at_ms: 2, speaker: "candidate", text: "hi", source: "telepathy" },
      }),
    ).toThrow("event.source");
  });

  it("reads whether a session is spoken, and a text interview when it is left out", () => {
    const session = { session_id: "s", problem: designProblem, state: makeState() };
    expect(decode(sessionDecoder, session).mode).toBe("text");
    expect(decode(sessionDecoder, { ...session, mode: "voice" }).mode).toBe("voice");
    expect(() => decode(sessionDecoder, { ...session, mode: "video" })).toThrow("mode");
  });
});
