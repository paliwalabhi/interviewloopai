// What the clock shows. All of it comes from the server's state; the browser only adds the time
// since that state was read.

import type { SessionState } from "../api/schemas";

/** From this much time left, the clock turns red and a banner stays up. */
export const ENDING_MS = 5 * 60_000;

/** The server's clock now: its last reading plus the time since that reading. */
export function elapsedNow(state: SessionState, msSinceRead: number): number {
  return state.ended ? state.elapsed_ms : state.elapsed_ms + Math.max(0, msSinceRead);
}

export interface TimerView {
  /** Time left in the interview, or in the open question when there are several, never below
   * zero. Null after the end. */
  leftMs: number | null;
  /** True in the last five minutes. */
  ending: boolean;
}

export function timerView(state: SessionState, now: number): TimerView {
  // With several questions the open one moves on by itself at its own end, so that is shown.
  const ends = state.question_count > 1 ? state.question_ends_ms : state.session_ends_ms;
  const leftMs = ends === null ? null : Math.max(0, ends - now);
  return { leftMs, ending: !state.ended && leftMs !== null && leftMs <= ENDING_MS };
}

/** Minutes and seconds, as 12:05. Rounds up, so the clock reads 00:00 only at the end. */
export function formatClock(ms: number): string {
  const seconds = Math.max(0, Math.ceil(Math.abs(ms) / 1000));
  const mm = Math.floor(seconds / 60);
  const ss = seconds % 60;
  return `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}`;
}
