// The candidate's past interviews, newest first. Each opens its interview, replay or scorecard.

import type { SessionSummary } from "../api/schemas";

const EVALUATION: Record<NonNullable<SessionSummary["evaluation"]>, string> = {
  not_started: "Not scored yet",
  running: "Scoring",
  evaluated: "Scored",
  failed: "Scoring failed",
};

function when(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function HistoryList({ sessions }: { sessions: readonly SessionSummary[] }) {
  if (sessions.length === 0) return <p>No interviews yet.</p>;
  return (
    <ul className="history" aria-label="Your interviews">
      {sessions.map((s) => {
        const open = `?session=${encodeURIComponent(s.session_id)}`;
        return (
          <li key={s.session_id} className="history-item" data-session={s.session_id}>
            <h2>{s.problem_title}</h2>
            <p className="history-meta">
              <time dateTime={s.started_at}>{when(s.started_at)}</time>,{" "}
              {s.mode === "voice" ? "Spoken" : "Typed"}, {s.ended ? "Ended" : "In progress"}
              {s.evaluation !== null && `, ${EVALUATION[s.evaluation]}`}
            </p>
            <p className="history-links">
              <a href={open}>Open</a>
              {s.replay_seq !== null && (
                <>
                  {" "}
                  <a href={`${open}&seq=${String(s.replay_seq)}`}>Replay</a>
                </>
              )}
              {s.ended && (
                <>
                  {" "}
                  <a href={`${open}#scorecard`}>Scorecard</a>
                </>
              )}
            </p>
          </li>
        );
      })}
    </ul>
  );
}
