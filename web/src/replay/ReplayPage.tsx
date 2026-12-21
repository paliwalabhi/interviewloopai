// The replay page, opened by `?session=<id>&seq=<N>`: it loads the whole log and marks event N.
// Picking another event changes the address without reloading.

import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { LogEvent, Problem } from "../api/schemas";
import { withSessionId } from "../app/url";
import { quoteHref } from "../scorecard/view";
import { ReplayView } from "./ReplayView";
import { timeline } from "./state";

const ExcalidrawBoard = lazy(() => import("../board/ExcalidrawBoard"));

export interface ReplayPageProps {
  client: ApiClient;
  sessionId: string;
  /** From the address: a seq, null when it names none, or "invalid". */
  seq: number | null | "invalid";
}

function message(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong.";
}

export function ReplayPage({ client, sessionId, seq: fromAddress }: ReplayPageProps) {
  const [loaded, setLoaded] = useState<{ problem: Problem; events: LogEvent[] } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [seq, setSeq] = useState(fromAddress);
  const [jumpMs, setJumpMs] = useState<number | null>(null);
  const jumpStarted = useRef<number | null>(null);

  useEffect(() => {
    setSeq(fromAddress);
  }, [fromAddress]);

  useEffect(() => {
    const run = { cancelled: false };
    void (async () => {
      try {
        const session = await client.getSession(sessionId);
        const events = await client.getEvents(sessionId, 0);
        if (!run.cancelled) setLoaded({ problem: session.problem, events });
      } catch (err) {
        if (!run.cancelled) setProblem(message(err));
      }
    })();
    return () => {
      run.cancelled = true;
    };
  }, [client, sessionId]);

  const shown = seq ?? timeline(loaded?.events ?? []).at(-1)?.seq ?? null;

  // Scroll the marked event into view, and time a jump from the click to the drawn page.
  useLayoutEffect(() => {
    if (!loaded || shown === null || shown === "invalid") return;
    document.getElementById(`event-${String(shown)}`)?.scrollIntoView({ block: "center" });
    if (jumpStarted.current !== null) {
      setJumpMs(Math.round(performance.now() - jumpStarted.current));
      jumpStarted.current = null;
    }
  }, [loaded, shown]);

  const back = withSessionId(window.location.href, sessionId);

  if (problem) {
    return (
      <main className="session">
        <p role="alert">{problem}</p>
        <a href="/">Back to the problems</a>
      </main>
    );
  }
  if (!loaded || shown === null) return <main className="session">Loading the replay</main>;

  return (
    <main className="session replay-page" data-testid="replay" data-jump-ms={jumpMs ?? undefined}>
      <header className="session-header">
        <h1>Replay: {loaded.problem.title}</h1>
        <a href={back}>Back to the interview</a>
      </header>
      <ReplayView
        sessionId={sessionId}
        events={loaded.events}
        seq={shown}
        onPick={(next, click) => {
          click.preventDefault();
          jumpStarted.current = performance.now();
          window.history.pushState(null, "", quoteHref(sessionId, next));
          setSeq(next);
        }}
        renderBoard={(scene, at) => (
          <div className="board-host replay-board">
            <Suspense fallback={<p className="board-loading">Loading the drawing</p>}>
              <ExcalidrawBoard key={at} initialScene={scene} readOnly onChange={() => undefined} />
            </Suspense>
          </div>
        )}
      />
    </main>
  );
}
