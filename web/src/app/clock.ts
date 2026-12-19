// What the stage bar, the timer and the overrun warning show. All of it comes from the server's
// state; the browser only adds the time since that state was read.

import type { LogEvent, Problem, SessionState } from "../api/schemas";

export type StageStatus = "done" | "current" | "upcoming" | "not_reached";

export interface StageView {
  id: string;
  name: string;
  minutes: number;
  status: StageStatus;
}

/** The stages entered so far, from the log's `phase_entered` events. */
export function enteredStages(events: readonly LogEvent[]): Set<string> {
  const entered = new Set<string>();
  for (const { event } of events) if (event.kind === "phase_entered") entered.add(event.phase);
  return entered;
}

export function stageViews(
  problem: Problem,
  state: SessionState,
  entered: ReadonlySet<string>,
): StageView[] {
  const current = state.ended ? -1 : problem.stages.findIndex((s) => s.id === state.stage);
  return problem.stages.map((stage, i) => {
    let status: StageStatus;
    if (i === current) status = "current";
    else if (state.ended) status = entered.has(stage.id) ? "done" : "not_reached";
    else if (current >= 0 && i < current) status = entered.has(stage.id) ? "done" : "not_reached";
    else status = "upcoming";
    return { ...stage, status };
  });
}

/** The server's clock now: its last reading plus the time since that reading. */
export function elapsedNow(state: SessionState, msSinceRead: number): number {
  return state.ended ? state.elapsed_ms : state.elapsed_ms + Math.max(0, msSinceRead);
}

export interface TimerView {
  /** Time left in the stage. Negative once the deadline has passed. */
  stageLeftMs: number | null;
  totalLeftMs: number | null;
}

export function timerView(state: SessionState, now: number): TimerView {
  return {
    stageLeftMs: state.stage_ends_ms === null ? null : state.stage_ends_ms - now,
    totalLeftMs: state.session_ends_ms === null ? null : state.session_ends_ms - now,
  };
}

/** Minutes and seconds, as 12:05. Rounds up, so the clock reads 00:00 only at the deadline. */
export function formatClock(ms: number): string {
  const seconds = Math.max(0, Math.ceil(Math.abs(ms) / 1000));
  const mm = Math.floor(seconds / 60);
  const ss = seconds % 60;
  return `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}`;
}

/** The warning to show past a deadline in `grace` or `warn` mode, or null. */
export function overrunMessage(state: SessionState, now: number): string | null {
  if (!state.overrun_warning || state.ended) return null;
  if (state.deadline_mode === "grace" && state.stage_ends_ms !== null) {
    const left = state.stage_ends_ms + state.grace_seconds * 1000 - now;
    return `Time is up for this stage. It moves on in ${formatClock(left)}.`;
  }
  return "Time is up for this stage. Move on when you are ready.";
}

/** The stage after the current one, or null in the last stage and after the end. */
export function nextStage(problem: Problem, state: SessionState): string | null {
  if (state.ended || state.stage === null) return null;
  const i = problem.stages.findIndex((s) => s.id === state.stage);
  return i >= 0 && i + 1 < problem.stages.length ? (problem.stages[i + 1]?.id ?? null) : null;
}
