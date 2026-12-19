import { describe, expect, it } from "vitest";

import { advanceBeforeEnd, hiddenRunDue } from "./hidden";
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

describe("advanceBeforeEnd", () => {
  it("leaves the hidden tests stage first, so the hidden run is recorded before the end", () => {
    expect(advanceBeforeEnd(codingProblem, makeState({ stage: "test" }))).toBe("test");
  });

  it("does nothing in any other stage", () => {
    expect(advanceBeforeEnd(codingProblem, makeState({ stage: "clarify" }))).toBeNull();
    expect(
      advanceBeforeEnd(codingProblem, makeState({ stage: "wrap_up", hidden_tests_released: true })),
    ).toBeNull();
    expect(advanceBeforeEnd(designProblem, makeState({ stage: "requirements" }))).toBeNull();
  });

  it("cannot leave a hidden tests stage that is the last stage", () => {
    const last = { ...codingProblem, hidden_tests_stage: "wrap_up" };
    expect(advanceBeforeEnd(last, makeState({ stage: "wrap_up" }))).toBeNull();
  });
});
