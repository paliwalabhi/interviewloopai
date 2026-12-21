// Attempts at one interview, linked by "Try again", grouped so they show together.

import type { SessionSummary } from "../api/schemas";

/**
 * Groups each session with the attempts it tries again, as far as the page shows them. Groups
 * come in the page's order, newest first, and each group lists its attempts oldest first.
 */
export function groupAttempts(sessions: readonly SessionSummary[]): SessionSummary[][] {
  const byId = new Map(sessions.map((s) => [s.session_id, s]));
  const rootOf = (s: SessionSummary): string => {
    let current = s;
    const seen = new Set<string>();
    while (current.retry_of !== null && !seen.has(current.session_id)) {
      seen.add(current.session_id);
      const before = byId.get(current.retry_of);
      if (before === undefined) break;
      current = before;
    }
    return current.session_id;
  };
  const groups = new Map<string, SessionSummary[]>();
  for (const s of sessions) {
    const root = rootOf(s);
    groups.set(root, [...(groups.get(root) ?? []), s]);
  }
  return [...groups.values()].map((g) =>
    [...g].sort((a, b) => a.started_at.localeCompare(b.started_at)),
  );
}
