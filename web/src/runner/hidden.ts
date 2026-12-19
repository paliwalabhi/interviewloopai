// When the hidden tests run. They open once the session leaves the problem's hidden tests stage,
// and run once, on the latest code, while the interview is still open so the run is recorded.

import type { LogEvent, Problem, SessionState } from "../api/schemas";

function hasHiddenRun(events: readonly LogEvent[]): boolean {
  return events.some((e) => e.event.kind === "test_run" && e.event.suite === "hidden");
}

/** Whether to run the hidden tests now: they are open, the interview is not over and no hidden
 * run is in the log yet. */
export function hiddenRunDue(
  problem: Problem,
  state: SessionState,
  events: readonly LogEvent[],
): boolean {
  return (
    problem.hidden_tests_stage !== null &&
    state.hidden_tests_released &&
    !state.ended &&
    !hasHiddenRun(events)
  );
}

/**
 * The stage to leave before ending, or null. Ending in the hidden tests stage would open the
 * hidden tests only once nothing more can be recorded, so the page leaves the stage first, runs
 * them, then ends. The last stage cannot be left, so there the interview just ends.
 */
export function advanceBeforeEnd(problem: Problem, state: SessionState): string | null {
  const stage = problem.hidden_tests_stage;
  if (stage === null || state.stage !== stage || state.hidden_tests_released) return null;
  const last = problem.stages.at(-1)?.id;
  return stage === last ? null : stage;
}
