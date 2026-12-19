import { useEffect, useMemo, useRef } from "react";

import { ApiError } from "../api/client";

import type { ApiClient } from "../api/client";
import { ChatPanel } from "../chat/ChatPanel";
import { chatMessages } from "../chat/transcript";
import { CodeEditor } from "../editor/CodeEditor";
import { watchFocus } from "../editor/integrity";
import { latestSnapshot } from "../editor/latest";
import type { SnapshotScheduler } from "../editor/snapshots";
import {
  elapsedNow,
  enteredStages,
  nextStage,
  overrunMessage,
  stageViews,
  timerView,
} from "./clock";
import { OverrunWarning } from "./OverrunWarning";
import { StageBar } from "./StageBar";
import { Timer } from "./Timer";
import { useSession, useTicker } from "./useSession";

/** How often the timer redraws between reads of the state. */
const TICK_MS = 250;

export function SessionPage({ client, sessionId }: { client: ApiClient; sessionId: string }) {
  const session = useSession(client, sessionId);
  const { problem, server, chat } = session;
  const ended = server?.state.ended ?? false;
  const tick = useTicker(TICK_MS, server !== null && !ended);

  const stageNames = useMemo(
    () => new Map(problem?.stages.map((s) => [s.id, s.name]) ?? []),
    [problem],
  );
  const messages = useMemo(() => chatMessages(chat, stageNames), [chat, stageNames]);
  const snapshots = useRef<SnapshotScheduler | null>(null);

  // Focus loss is recorded and shown, never scored.
  const loaded = server !== null;
  const { notice } = session;
  useEffect(() => {
    if (!loaded || ended) return;
    return watchFocus((signal) => {
      client.sendIntegrity(sessionId, signal).catch((err: unknown) => {
        notice(err instanceof ApiError ? err.message : "A focus change wasn't recorded.");
      });
    });
  }, [client, sessionId, loaded, ended, notice]);

  // The editor opens on the last snapshot in the log. The API does not send starter code yet.
  const initialCode = useMemo(() => {
    const last = latestSnapshot(chat.events);
    return last ? { code: last.code, seq: last.seq } : { code: "", seq: null };
    // Read once, when the session has loaded; later snapshots come from the editor itself.
  }, [problem]);

  if (session.loadError) {
    return (
      <main className="session">
        <p role="alert">{session.loadError}</p>
        <a href="/">Back to the problems</a>
      </main>
    );
  }
  if (!problem || !server) return <main className="session">Loading the interview</main>;

  const { state } = server;
  const now = elapsedNow(state, tick - server.readAt);
  const next = nextStage(problem, state);
  const nextName = next ? stageNames.get(next) : undefined;

  return (
    <main className="session">
      <header className="session-header">
        <h1>{problem.title}</h1>
        <Timer view={timerView(state, now)} ended={ended} />
      </header>
      <StageBar stages={stageViews(problem, state, enteredStages(chat.events))} />
      <OverrunWarning message={overrunMessage(state, now)} />
      {session.connectionError && (
        <p className="connection" role="status">
          {session.connectionError} Trying again.
        </p>
      )}
      <details className="statement" open>
        <summary>The problem</summary>
        <p>{problem.statement}</p>
      </details>
      <div
        className={problem.interview_type === "coding" ? "workspace workspace-coding" : "workspace"}
      >
        {problem.interview_type === "coding" && (
          <CodeEditor
            client={client}
            sessionId={sessionId}
            initial={initialCode}
            readOnly={ended}
            snapshots={snapshots}
          />
        )}
        <ChatPanel
          messages={messages}
          disabled={ended}
          sending={session.sending}
          onSend={session.send}
        />
      </div>
      {!ended && (
        <div className="controls">
          {next !== null && (
            <button type="button" disabled={session.busy} onClick={() => void session.advance()}>
              Next stage{nextName ? `: ${nextName}` : ""}
            </button>
          )}
          <button
            type="button"
            className="end"
            disabled={session.busy}
            onClick={() => void session.end(() => snapshots.current?.flush() ?? Promise.resolve())}
          >
            End the interview
          </button>
        </div>
      )}
      {ended && <a href="/">Start another interview</a>}
    </main>
  );
}
