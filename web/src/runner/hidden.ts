// When the hidden tests run. They open once the session leaves the problem's hidden tests stage,
// or ends. They run once on the latest code when they open, and once more after the end if the
// last code has no run yet. The server takes that one run after the end.

import type { LogEvent, Problem, SessionState } from "../api/schemas";
import { latestSnapshot } from "../editor/latest";

function hasHiddenRun(events: readonly LogEvent[]): boolean {
  return events.some((e) => e.event.kind === "test_run" && e.event.suite === "hidden");
}

/** Whether to run the hidden tests during the interview: they are open and no hidden run is in
 * the log yet. */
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

/** After the end, the last code if no hidden run has seen it, or null. `events` must be the whole
 * log as the server has it. */
export function unrunSnapshot(events: readonly LogEvent[]): { code: string; seq: number } | null {
  const last = latestSnapshot(events);
  if (last === null) return null;
  const ran = events.some(
    (e) =>
      e.event.kind === "test_run" && e.event.suite === "hidden" && e.event.code_seq === last.seq,
  );
  return ran ? null : last;
}
