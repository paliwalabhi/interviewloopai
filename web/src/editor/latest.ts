import type { LogEvent, Problem } from "../api/schemas";

/** The last code snapshot in the log, so a reload opens the editor where the candidate left it. */
export function latestSnapshot(events: readonly LogEvent[]): { code: string; seq: number } | null {
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i];
    if (e?.event.kind === "code_snapshot") return { code: e.event.code, seq: e.seq };
  }
  return null;
}

/**
 * The code the editor opens with: the last snapshot in the log, or for a new session the
 * problem's starter code, which is not a snapshot until the candidate saves it.
 */
export function initialCode(
  problem: Problem,
  events: readonly LogEvent[],
): { code: string; seq: number | null } {
  return latestSnapshot(events) ?? { code: problem.starter_code ?? "", seq: null };
}
