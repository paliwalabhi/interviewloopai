// When the page nudges the interviewer, so it can offer a hint after the candidate has been quiet.
// The server decides whether the quiet time calls for an offer; the page only asks.

import type { SessionState } from "../api/schemas";

/** How often the page nudges while the interview is open (docs/api.md suggests 10 seconds). */
export const NUDGE_MS = 10_000;

/** Whether to nudge now: the interview is open, no offer is waiting and no turn is sending. */
export function nudgeDue(state: SessionState | null, sending: boolean): boolean {
  return state !== null && !state.ended && !state.hint_offer_open && !sending;
}
