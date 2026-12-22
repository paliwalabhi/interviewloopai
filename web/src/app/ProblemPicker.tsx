import { useEffect, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { Problem } from "../api/schemas";

export function ProblemPicker({
  client,
  onStarted,
}: {
  client: ApiClient;
  onStarted: (sessionId: string) => void;
}) {
  const [problems, setProblems] = useState<Problem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState<string | null>(null);
  // The problem whose voice notice is open.
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    client.problems().then(
      (list) => {
        if (!cancelled) setProblems(list);
      },
      (err: unknown) => {
        if (!cancelled)
          setError(err instanceof ApiError ? err.message : "The problems could not be loaded.");
      },
    );
    return () => {
      cancelled = true;
    };
  }, [client]);

  const start = async (id: string, mode: "text" | "voice" = "text"): Promise<void> => {
    setStarting(id);
    try {
      onStarted((await client.createSession(id, mode)).session_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The interview could not start.");
      setStarting(null);
    }
  };

  return (
    <main className="picker">
      <h1>InterviewLoop AI</h1>
      <p>Pick an interview. It ends at its planned time.</p>
      <p>
        <a href="?view=history">Your interviews</a>
      </p>
      {error && <p role="alert">{error}</p>}
      {problems === null && !error && <p>Loading problems</p>}
      <ul className="problems">
        {problems?.map((p) => (
          <li key={p.id} className="problem">
            <h2>{p.title}</h2>
            <p className="problem-meta">
              {p.interview_type === "coding" ? "Coding interview" : "System design interview"},{" "}
              {p.stages.reduce((sum, s) => sum + s.minutes, 0)} minutes
            </p>
            <button type="button" disabled={starting !== null} onClick={() => void start(p.id)}>
              {starting === p.id ? "Starting" : "Start"}
            </button>{" "}
            <button
              type="button"
              disabled={starting !== null}
              aria-expanded={notice === p.id}
              onClick={() => {
                setNotice(notice === p.id ? null : p.id);
              }}
            >
              Spoken interview
            </button>
            {notice === p.id && <VoiceNotice onBegin={() => void start(p.id, "voice")} />}
          </li>
        ))}
      </ul>
    </main>
  );
}

/** Read before a spoken interview begins. */
function VoiceNotice({ onBegin }: { onBegin: () => void }) {
  return (
    <div className="voice-notice" role="region" aria-label="Before you speak">
      <p>
        The interviewer listens and talks. You speak, and you can still type. There is no button to
        press between answers.
      </p>
      <ul>
        <li>
          With a free Gemini key, Google uses your audio to improve its products, and people may
          listen to it.
        </li>
        <li>Use headphones, so the interviewer does not hear itself.</li>
        <li>This app does not store your audio.</li>
      </ul>
      <button type="button" onClick={onBegin}>
        Begin speaking
      </button>
    </div>
  );
}
