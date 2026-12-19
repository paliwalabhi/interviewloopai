import type { RunOutcome } from "./runner";

/** The limits on `BrowserTestRun.failures` in docs/api.md. */
const MAX_FAILURES = 200;
const MAX_FAILURE_CHARS = 500;

export interface BrowserTestRun {
  suite: "visible" | "hidden";
  code_seq: number;
  passed: number;
  failed: number;
  failures: string[];
}

/**
 * The test run to record for a result, tied to the snapshot it ran on. Code that does not load
 * runs no test, so it is recorded with no tests counted and the error as its one failure.
 */
export function toTestRun(
  result: Extract<RunOutcome, { kind: "result" }>,
  codeSeq: number,
  suite: "visible" | "hidden" = "visible",
): BrowserTestRun {
  const failures = result.error === null ? result.failures : [result.error];
  return {
    suite,
    code_seq: codeSeq,
    passed: result.passed,
    failed: result.failed,
    failures: failures.slice(0, MAX_FAILURES).map((f) => f.slice(0, MAX_FAILURE_CHARS)),
  };
}
