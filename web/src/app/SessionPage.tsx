import { useEffect, useMemo, useRef, useState } from "react";

import { ApiError } from "../api/client";

import type { ApiClient } from "../api/client";
import { Board } from "../board/Board";
import type { DiagramSaver } from "../board/saver";
import { latestScene } from "../board/scene";
import { ChatPanel } from "../chat/ChatPanel";
import { chatMessages } from "../chat/transcript";
import { CodeEditor } from "../editor/CodeEditor";
import { watchFocus } from "../editor/integrity";
import { initialCode } from "../editor/latest";
import type { SnapshotScheduler } from "../editor/snapshots";
import { advanceBeforeEnd } from "../runner/hidden";
import { RunTests, TestResult } from "../runner/RunTests";
import { ScorecardPanel } from "../scorecard/ScorecardPanel";
import { quoteHref } from "../scorecard/view";
import { SessionTests } from "../runner/suites";
import { useHiddenRun } from "../runner/useHiddenRun";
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
  const initialDrawing = useMemo(() => (problem ? latestScene(chat.events) : null), [problem]);
  const messages = useMemo(() => chatMessages(chat, stageNames), [chat, stageNames]);
  const snapshots = useRef<SnapshotScheduler | null>(null);
  const board = useRef<DiagramSaver | null>(null);
  const [tests] = useState(() => new SessionTests(client, sessionId));
  useEffect(
    () => () => {
      tests.dispose();
    },
    [tests],
  );
  const hidden = useHiddenRun(tests, snapshots, problem, server?.state ?? null, chat.events);

  // Save the last code. If the interview ends in the hidden tests stage, leave that stage first,
  // so the hidden tests open while a run can still be recorded, and run them before the end.
  const beforeEnd = async (): Promise<void> => {
    await Promise.all([snapshots.current?.flush(), board.current?.flush()]);
    if (problem?.hidden_tests_stage == null) return;
    const now = await client.getState(sessionId);
    const from = advanceBeforeEnd(problem, now);
    const open =
      from !== null
        ? (await client.advance(sessionId, from)).hidden_tests_released
        : now.hidden_tests_released;
    if (open) await hidden.runOnce();
  };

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

  // Read once, when the session has loaded; later snapshots come from the editor itself.
  const initial = useMemo(
    () => (problem ? initialCode(problem, chat.events) : { code: "", seq: null }),
    [problem],
  );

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
      <div className={`workspace workspace-${problem.interview_type}`}>
        {problem.interview_type === "coding" && (
          <div className="code-pane">
            <CodeEditor
              client={client}
              sessionId={sessionId}
              initial={initial}
              readOnly={ended}
              snapshots={snapshots}
            />
            <RunTests tests={tests} snapshots={snapshots} disabled={ended} />
            <TestResult status={hidden.status} suite="hidden" />
          </div>
        )}
        {problem.interview_type === "design" && (
          <Board
            client={client}
            sessionId={sessionId}
            initialScene={initialDrawing}
            readOnly={ended}
            saver={board}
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
            onClick={() => void session.end(beforeEnd)}
          >
            End the interview
          </button>
        </div>
      )}
      {ended && <ScorecardPanel client={client} sessionId={sessionId} />}
      {ended && chat.events[0] && (
        <p>
          <a href={quoteHref(sessionId, chat.events[0].seq)}>Replay the interview</a>
        </p>
      )}
      {ended && <a href="/">Start another interview</a>}
    </main>
  );
}
