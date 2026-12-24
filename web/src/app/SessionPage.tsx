import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";

import { ApiError } from "../api/client";

import type { ApiClient } from "../api/client";
import type { Problem } from "../api/schemas";
import type { DiagramSaver } from "../board/saver";
import { ChatPanel } from "../chat/ChatPanel";
import { latestFromInterviewer, trailingNotice } from "../chat/latest";
import { chatMessages } from "../chat/transcript";
import { type IntegritySignal, watchFocus } from "../editor/integrity";
import type { SnapshotScheduler } from "../editor/snapshots";
import { timeline } from "../replay/state";
import { useFinishedHiddenRuns } from "../runner/useFinishedHiddenRuns";
import { FeedbackForm } from "../scorecard/FeedbackForm";
import { ScorecardPanel } from "../scorecard/ScorecardPanel";
import { quoteHref } from "../scorecard/view";
import { elapsedNow, timerView } from "./clock";
import { EndButton } from "./EndButton";
import { LEVEL_NAMES } from "./levels";
import { questionEvents, questionLabel } from "./questions";
import { QuestionWork } from "./QuestionWork";
import { Timer } from "./Timer";
import { useSession, useTicker } from "./useSession";
import { VoicePanel } from "../voice/VoicePanel";

/** How often the timer redraws between reads of the state. */
const TICK_MS = 250;

export function SessionPage({ client, sessionId }: { client: ApiClient; sessionId: string }) {
  const session = useSession(client, sessionId);
  const { problem, server, chat, questions, questionIndex } = session;
  const ended = server?.state.ended ?? false;
  const tick = useTicker(TICK_MS, server !== null && !ended);
  const several = questions.length > 1;

  const messages = useMemo(() => chatMessages(chat), [chat]);
  const workEvents = useMemo(
    () => (several ? questionEvents(chat.events, questionIndex) : chat.events),
    [several, chat.events, questionIndex],
  );
  // In a spoken interview the transcript stays closed until asked for, so the work leads.
  const [transcript, setTranscript] = useState(false);
  const showTranscript = useCallback(() => {
    setTranscript(true);
  }, []);
  const snapshots = useRef<SnapshotScheduler | null>(null);
  const board = useRef<DiagramSaver | null>(null);
  const readLog = useCallback(() => client.getEvents(sessionId, 0), [client, sessionId]);
  // The problem of each question seen here, for the hidden run once that question is finished.
  const [known] = useState(() => new Map<number, Problem>());
  if (problem) known.set(questionIndex, problem);
  useFinishedHiddenRuns(client, sessionId, questions, server?.state ?? null, known, readLog);

  // Save the last code and drawing before the end, or before the next question, after which
  // nothing more is taken for this one.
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
  const label = questionLabel(questions, questionIndex);
  // The state goes to the work area only while it is about the question shown there.
  const workState = state.question_index === questionIndex ? state : null;
  const lastQuestion = questionIndex + 1 >= Math.max(questions.length, 1);

  return (
    <main className={`session ${ended ? "session-ended" : "session-live"}`}>
      <header className="session-header">
        <h1>{problem.title}</h1>
        {label !== null && <span className="session-question">{label}</span>}
        <span className="session-level">{LEVEL_NAMES[session.jobLevel]}</span>
        <Timer view={timerView(state, now)} ended={ended} />
        {!ended && !lastQuestion && (
          <button
            type="button"
            disabled={session.busy || workState === null}
            onClick={() => void session.nextQuestion(beforeEnd)}
          >
            Next question
          </button>
        )}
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
          <QuestionWork
            key={questionIndex}
            client={client}
            sessionId={sessionId}
            problem={problem}
            question={several ? questionIndex : undefined}
            events={workEvents}
            state={workState}
            ended={ended}
            snapshots={snapshots}
            board={board}
            readLog={readLog}
          />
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
