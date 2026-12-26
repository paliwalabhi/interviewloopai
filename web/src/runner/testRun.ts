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
  outcome: "ran" | "load_error" | "timeout";
}

/**
 * The test run to record for a result, tied to the snapshot it ran on. Code that does not load
 * or was stopped has no tests counted, and the reason as its one failure.
 */
export function toTestRun(
  result: Extract<RunOutcome, { kind: "result" | "timeout" }>,
  codeSeq: number,
  suite: "visible" | "hidden" = "visible",
): BrowserTestRun {
  const run = { suite, code_seq: codeSeq, passed: 0, failed: 0 };
  if (result.kind === "timeout")
    return {
      ...run,
      failures: ["The code ran for more than 5 seconds and was stopped."],
      outcome: "timeout",
    };
  if (result.error !== null)
    return {
      ...run,
      failures: [result.error.slice(0, MAX_FAILURE_CHARS)],
      outcome: "load_error",
    };
  return {
    ...run,
    passed: result.passed,
    failed: result.failed,
    failures: result.failures.slice(0, MAX_FAILURES).map((f) => f.slice(0, MAX_FAILURE_CHARS)),
    outcome: "ran",
  };
}
