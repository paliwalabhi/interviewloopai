import { useCallback, useEffect, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { SessionSummary } from "../api/schemas";
import { HistoryList } from "./HistoryList";

export function HistoryPage({ client }: { client: ApiClient }) {
  const [sessions, setSessions] = useState<SessionSummary[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [withWords, setWithWords] = useState(false);

  const retry = (sessionId: string): void => {
    client.retry(sessionId).then(
      (again) => {
        window.location.assign(`?session=${encodeURIComponent(again.session_id)}`);
      },
      (err: unknown) => {
        setError(err instanceof ApiError ? err.message : "The interview could not start again.");
      },
    );
  };

  // The file is downloaded by the browser itself, so the page never holds it.
  const exportFile = (): void => {
    const link = document.createElement("a");
    link.href = client.exportUrl(withWords);
    link.download = "interviewloop-export.json";
    link.click();
  };

  const load = useCallback(
    async (offset: number): Promise<void> => {
      setLoading(true);
      try {
        const page = await client.listSessions(offset);
        setSessions((before) => [...(offset === 0 ? [] : (before ?? [])), ...page.sessions]);
        setNext(page.next_offset);
        setError(null);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Your interviews could not be loaded.");
      } finally {
        setLoading(false);
      }
    },
    [client],
  );

  useEffect(() => {
    void load(0);
  }, [load]);

  return (
    <main className="history-page">
      <h1>Your interviews</h1>
      <p>
        <a href="/">Start a new interview</a>
      </p>
      {error && <p role="alert">{error}</p>}
      {sessions === null && !error && <p>Loading your interviews</p>}
      <section className="export" aria-label="Export">
        <p>
          Export your feedback, disputes, problems and levels as one file to send to the owner. It
          never holds a key.
        </p>
        <label>
          <input
            type="checkbox"
            checked={withWords}
            onChange={(e) => {
              setWithWords(e.target.checked);
            }}
          />{" "}
          Include what was said in each interview
        </label>{" "}
        <button type="button" onClick={exportFile}>
          Export
        </button>
      </section>
      {sessions !== null && <HistoryList sessions={sessions} onRetry={retry} />}
      {next !== null && (
        <button type="button" disabled={loading} onClick={() => void load(next)}>
          {loading ? "Loading" : "Show older interviews"}
        </button>
      )}
    </main>
  );
}
