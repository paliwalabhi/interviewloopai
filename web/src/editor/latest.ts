import type { LogEvent } from "../api/schemas";

/** The last code snapshot in the log, so a reload opens the editor where the candidate left it. */
export function latestSnapshot(events: readonly LogEvent[]): { code: string; seq: number } | null {
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i];
    if (e?.event.kind === "code_snapshot") return { code: e.event.code, seq: e.seq };
  }
  return null;
}
