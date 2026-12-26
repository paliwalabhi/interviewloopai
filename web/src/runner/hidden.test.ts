import { describe, expect, it } from "vitest";

import { hiddenRunDue, unrunSnapshot } from "./hidden";
import { codingProblem, designProblem, makeState } from "../test/fixtures";
import type { LogEvent } from "../api/schemas";

const hiddenRun: LogEvent = {
  seq: 9,
  event: {
    kind: "test_run",
    at_ms: 9,
    suite: "hidden",
    code_seq: 8,
    passed: 16,
    failed: 0,
    failures: [],
    provenance: "browser",
    outcome: "ran",
  },
};

describe("hiddenRunDue", () => {
  it("is due once the hidden tests are open and the interview is still going", () => {
    const state = makeState({ stage: "wrap_up", hidden_tests_released: true });
    expect(hiddenRunDue(codingProblem, state, [])).toBe(true);
  });

  it("is not due before they open, after a hidden run, or after the end", () => {
    expect(hiddenRunDue(codingProblem, makeState({ stage: "test" }), [])).toBe(false);
    const open = makeState({ stage: "wrap_up", hidden_tests_released: true });
    expect(hiddenRunDue(codingProblem, open, [hiddenRun])).toBe(false);
    expect(hiddenRunDue(codingProblem, { ...open, ended: true }, [])).toBe(false);
  });

  it("is never due for a problem with no hidden tests stage", () => {
    expect(hiddenRunDue(designProblem, makeState({ hidden_tests_released: true }), [])).toBe(false);
  });
});

describe("unrunSnapshot", () => {
  const snapshot = (seq: number): LogEvent => ({
    seq,
    event: { kind: "code_snapshot", at_ms: seq, language: "python", code: `v = ${String(seq)}` },
  });

  it("is the last code, when no hidden run has seen it", () => {
    expect(unrunSnapshot([snapshot(2)])).toEqual({ seq: 2, code: "v = 2" });
    expect(unrunSnapshot([snapshot(8), hiddenRun, snapshot(10)])).toEqual({
      seq: 10,
      code: "v = 10",
    });
  });

  it("is nothing once the last code has a hidden run, or with no code at all", () => {
    expect(unrunSnapshot([snapshot(8), hiddenRun])).toBeNull();
    expect(unrunSnapshot([])).toBeNull();
  });
});
