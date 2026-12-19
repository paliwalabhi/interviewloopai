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

  const start = async (id: string): Promise<void> => {
    setStarting(id);
    try {
      onStarted((await client.createSession(id)).session_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The interview could not start.");
      setStarting(null);
    }
  };

  return (
    <main className="picker">
      <h1>InterviewLoop AI</h1>
      <p>Pick an interview. The server keeps the time for each stage.</p>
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
            </button>
          </li>
        ))}
      </ul>
    </main>
  );
}
