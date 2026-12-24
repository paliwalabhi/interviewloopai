import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";

import { ApiError } from "../api/client";

import type { ApiClient } from "../api/client";
import { Board } from "../board/Board";
import type { DiagramSaver } from "../board/saver";
import { latestScene } from "../board/scene";
import { ChatPanel } from "../chat/ChatPanel";
import { latestFromInterviewer, trailingNotice } from "../chat/latest";
import { chatMessages } from "../chat/transcript";
import { CodeEditor } from "../editor/CodeEditor";
import { type IntegritySignal, watchFocus } from "../editor/integrity";
import { initialCode } from "../editor/latest";
import type { SnapshotScheduler } from "../editor/snapshots";
import { timeline } from "../replay/state";
import { RunTests, TestResult } from "../runner/RunTests";
import { FeedbackForm } from "../scorecard/FeedbackForm";
import { ScorecardPanel } from "../scorecard/ScorecardPanel";
import { quoteHref } from "../scorecard/view";
import { SessionTests } from "../runner/suites";
import { useHiddenRun } from "../runner/useHiddenRun";
import { elapsedNow, timerView } from "./clock";
import { EndButton } from "./EndButton";
import { LEVEL_NAMES } from "./levels";
import { roundTypeOf } from "./roundTypes";
import { Timer } from "./Timer";
import { useSession, useTicker } from "./useSession";
import { VoicePanel } from "../voice/VoicePanel";

/** How often the timer redraws between reads of the state. */
const TICK_MS = 250;

export function SessionPage({ client, sessionId }: { client: ApiClient; sessionId: string }) {
  const session = useSession(client, sessionId);
  const { problem, server, chat } = session;
  const ended = server?.state.ended ?? false;
  const tick = useTicker(TICK_MS, server !== null && !ended);

  const initialDrawing = useMemo(() => (problem ? latestScene(chat.events) : null), [problem]);
  const messages = useMemo(() => chatMessages(chat), [chat]);
  // In a spoken interview the transcript stays closed until asked for, so the work leads.
  const [transcript, setTranscript] = useState(false);
  const showTranscript = useCallback(() => {
    setTranscript(true);
  }, []);
  const snapshots = useRef<SnapshotScheduler | null>(null);
  const board = useRef<DiagramSaver | null>(null);
  const [tests] = useState(() => new SessionTests(client, sessionId));
  useEffect(() => {
    if (problem) tests.setProblem(problem);
  }, [tests, problem]);
  useEffect(
    () => () => {
      tests.dispose();
    },
    [tests],
  );
  const readLog = useCallback(() => client.getEvents(sessionId, 0), [client, sessionId]);
  const hidden = useHiddenRun(
    tests,
    snapshots,
    problem,
    server?.state ?? null,
    chat.events,
    readLog,
  );

  // Save the last code and drawing before the end, after which nothing more is taken.
  const beforeEnd = async (): Promise<void> => {
    await Promise.all([snapshots.current?.flush(), board.current?.flush()]);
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

  // A paste into the chat is recorded by its length, as in the editor, and never scored.
  const sendPaste = useCallback(
    (signal: IntegritySignal) => {
      client.sendIntegrity(sessionId, signal).catch((err: unknown) => {
        notice(err instanceof ApiError ? err.message : "A paste wasn't recorded.");
      });
    },
    [client, sessionId, notice],
  );

  // The report is at the top, so the end of an interview shows it.
  useEffect(() => {
    if (ended) window.scrollTo(0, 0);
  }, [ended]);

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
  const firstListed = timeline(chat.events)[0];
  const spoken = session.mode === "voice";
  const transcriptShown = !spoken || transcript || ended;
  const latest = transcriptShown ? null : latestFromInterviewer(messages);
  const type = (): void => {
    flushSync(showTranscript);
    document.getElementById("turn")?.focus();
  };

  return (
    <main className={`session ${ended ? "session-ended" : "session-live"}`}>
      <header className="session-header">
        <h1>{problem.title}</h1>
        <span className="session-level">{LEVEL_NAMES[session.jobLevel]}</span>
        <Timer view={timerView(state, now)} ended={ended} />
        {!ended && <EndButton busy={session.busy} onEnd={() => void session.end(beforeEnd)} />}
      </header>
      {session.connectionError && (
        <p className="connection" role="status">
          {session.connectionError} Trying again.
        </p>
      )}
      {ended && (
        <div className="after">
          <nav className="after-actions" aria-label="What next">
            <button
              type="button"
              className="primary"
              onClick={() => {
                client.retry(sessionId).then(
                  (again) => {
                    window.location.assign(`?session=${encodeURIComponent(again.session_id)}`);
                  },
                  (err: unknown) => {
                    notice(
                      err instanceof ApiError
                        ? err.message
                        : "The interview could not start again.",
                    );
                  },
                );
              }}
            >
              Try again
            </button>
            {firstListed && (
              <a href={quoteHref(sessionId, firstListed.seq)}>Replay the interview</a>
            )}
            <a href="?view=history">Your interviews</a>
            <a href="/">Start another interview</a>
          </nav>
          <ScorecardPanel client={client} sessionId={sessionId} />
          <FeedbackForm
            onSend={async (rating, text) => {
              await client.sendFeedback(sessionId, rating, text);
            }}
          />
          <h2 className="work-title">Your work</h2>
        </div>
      )}
      <div className={`session-body session-${spoken ? "spoken" : "typed"}`}>
        <div className="work" data-testid="work">
          <details className="statement" open>
            <summary>The problem</summary>
            <p>{problem.statement}</p>
          </details>
          {problem.data_sql !== null && (
            <details className="tables" open>
              <summary>The tables</summary>
              <section aria-label="Tables">
                <pre>{problem.data_sql}</pre>
              </section>
            </details>
          )}
          {roundTypeOf(problem).editor && (
            <div className="code-pane">
              <CodeEditor
                client={client}
                sessionId={sessionId}
                initial={initial}
                readOnly={ended}
                snapshots={snapshots}
                language={roundTypeOf(problem).language ?? "python"}
              />
              <RunTests tests={tests} snapshots={snapshots} disabled={ended} />
              <TestResult status={hidden} suite="hidden" />
            </div>
          )}
          {roundTypeOf(problem).board && (
            <Board
              client={client}
              sessionId={sessionId}
              initialScene={initialDrawing}
              readOnly={ended}
              saver={board}
            />
          )}
        </div>
        <div className="talk-pane" data-testid="talk">
          {spoken && (
            <VoicePanel
              sessionId={sessionId}
              live={!ended}
              onEvent={session.addLive}
              onState={session.keepState}
              latest={latest && (latest.role === "hint" ? `Hint: ${latest.text}` : latest.text)}
              notice={transcriptShown ? null : trailingNotice(messages)}
              onFailed={showTranscript}
            >
              {!ended && (
                <>
                  <button type="button" onClick={type}>
                    Type
                  </button>
                  <button
                    type="button"
                    aria-expanded={transcript}
                    onClick={() => {
                      setTranscript(!transcript);
                    }}
                  >
                    Transcript
                  </button>
                </>
              )}
            </VoicePanel>
          )}
          <div className="transcript" hidden={!transcriptShown}>
            <ChatPanel
              messages={messages}
              disabled={ended}
              sending={session.sending}
              onSend={session.send}
              onPaste={sendPaste}
              onCorrect={ended ? undefined : session.correct}
            />
          </div>
        </div>
      </div>
    </main>
  );
}
