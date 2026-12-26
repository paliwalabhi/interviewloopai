import { describe, expect, it } from "vitest";

import { toTestRun } from "./testRun";

describe("toTestRun", () => {
  it("turns a result into a visible test run for the snapshot it ran on", () => {
    expect(
      toTestRun(
        {
          kind: "result",
          passed: 3,
          failed: 1,
          failures: ["test_b"],
          error: null,
          loadMs: 0,
          runMs: 0,
        },
        7,
      ),
    ).toEqual({
      suite: "visible",
      code_seq: 7,
      passed: 3,
      failed: 1,
      failures: ["test_b"],
      outcome: "ran",
    });
  });

  it("records code that does not load as a run with the error and no tests counted", () => {
    expect(
      toTestRun(
        {
          kind: "result",
          passed: 0,
          failed: 0,
          failures: [],
          error: "SyntaxError: bad input",
          loadMs: 0,
          runMs: 0,
        },
        7,
      ),
    ).toEqual({
      suite: "visible",
      code_seq: 7,
      passed: 0,
      failed: 0,
      failures: ["SyntaxError: bad input"],
      outcome: "load_error",
    });
  });

  it("records a run that was stopped with no tests counted and the reason as its failure", () => {
    expect(toTestRun({ kind: "timeout" }, 7, "hidden")).toEqual({
      suite: "hidden",
      code_seq: 7,
      passed: 0,
      failed: 0,
      failures: ["The code ran for more than 5 seconds and was stopped."],
      outcome: "timeout",
    });
  });

  it("keeps failures within the contract's limits", () => {
    const failures = Array.from({ length: 250 }, (_, i) => `test_${i}_${"x".repeat(600)}`);
    const run = toTestRun(
      { kind: "result", passed: 0, failed: 250, failures, error: null, loadMs: 0, runMs: 0 },
      1,
    );
    expect(run.failures).toHaveLength(200);
    expect(run.failures.every((f) => f.length <= 500)).toBe(true);
  });
});
