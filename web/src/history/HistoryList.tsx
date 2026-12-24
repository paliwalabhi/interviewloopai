// The candidate's past interviews, newest first. Each opens its interview, replay or scorecard.
// Attempts made with "Try again" show together, with no claim about how the scores moved.

import type { SessionSummary } from "../api/schemas";
import { LEVEL_NAMES } from "../app/levels";
import { groupAttempts } from "./attempts";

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

function Attempt({ s, label }: { s: SessionSummary; label: string | null }) {
  const open = `?session=${encodeURIComponent(s.session_id)}`;
  return (
    <div className="history-attempt" data-session={s.session_id}>
      <p className="history-meta">
        {label && <strong>{label}: </strong>}
        <time dateTime={s.started_at}>{when(s.started_at)}</time>,{" "}
        {s.mode === "voice" ? "Spoken" : "Typed"}, {LEVEL_NAMES[s.job_level]},{" "}
        {s.ended ? "Ended" : "In progress"}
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
    </div>
  );
}

export function HistoryList({
  sessions,
  onRetry,
}: {
  sessions: readonly SessionSummary[];
  /** Starts another attempt at the interview with this id. */
  onRetry?: (sessionId: string) => void;
}) {
  if (sessions.length === 0) return <p>No interviews yet.</p>;
  return (
    <ul className="history" aria-label="Your interviews">
      {groupAttempts(sessions).map((attempts) => {
        const newest = attempts.at(-1);
        if (newest === undefined) return null;
        const several = attempts.length > 1;
        return (
          <li key={attempts[0]?.session_id} className="history-item">
            <h2>
              {newest.problem_title}
              {newest.question_count > 1 &&
                ` and ${String(newest.question_count - 1)} more ${newest.question_count === 2 ? "question" : "questions"}`}
            </h2>
            {attempts.map((s, i) => (
              <Attempt
                key={s.session_id}
                s={s}
                label={several ? `Attempt ${String(i + 1)}` : null}
              />
            ))}
            {newest.ended && (
              <button type="button" onClick={() => onRetry?.(newest.session_id)}>
                Try again
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
