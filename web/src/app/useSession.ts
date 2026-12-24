// Loads one session, keeps its state current by polling the server, and runs the candidate's
// actions. The server owns time and stages; this hook only asks and shows.

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { JobLevel, LogEvent, Problem, Question, SessionState } from "../api/schemas";
import { NUDGE_MS, nudgeDue } from "./nudge";
import {
  addEvents,
  addNotice,
  applyFrame,
  type ChatState,
  emptyChat,
  syncedSeq,
} from "../chat/transcript";

/** How often the state is read, for the timer, stage changes and the end. */
export const STATE_POLL_MS = 1000;

export interface ServerState {
  state: SessionState;
  /** `performance.now()` when the state was read. */
  readAt: number;
}

export interface SessionView {
  /** The problem of the question open now, or of the last one after the end. */
  problem: Problem | null;
  /** The question `problem` belongs to, from 0. */
  questionIndex: number;
  /** Every question of the session, in order. One for most sessions. */
  questions: Question[];
  /** How the interview is held. A spoken one gets its hint offers from the voice server. */
  mode: "text" | "voice";
  jobLevel: JobLevel;
  server: ServerState | null;
  chat: ChatState;
  sending: boolean;
  busy: boolean;
  /** A problem reaching the server, shown until the next read works. */
  connectionError: string | null;
  loadError: string | null;
  send: (text: string) => Promise<void>;
  /** Ends the interview. `beforeEnd` runs first, such as saving the last code. */
  end: (beforeEnd?: () => Promise<unknown>) => Promise<void>;
  /** Leaves the open question for the next one. `beforeNext` runs first, as for the end. */
  nextQuestion: (beforeNext?: () => Promise<unknown>) => Promise<void>;
  /** Shows a line in the conversation, such as a signal that could not be recorded. */
  notice: (text: string) => void;
  /** An event or the state sent on the voice socket. */
  addLive: (event: LogEvent) => void;
  keepState: (state: SessionState) => void;
  /** Replaces the words of a spoken turn of the candidate's. */
  correct: (seq: number, text: string) => Promise<void>;
}

function message(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong.";
}

export function useSession(client: ApiClient, sessionId: string): SessionView {
  const [problem, setProblem] = useState<Problem | null>(null);
  const [questionIndex, setQuestionIndex] = useState(0);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [mode, setMode] = useState<"text" | "voice">("text");
  const [jobLevel, setJobLevel] = useState<JobLevel>("senior");
  const [server, setServer] = useState<ServerState | null>(null);
  const [chat, setChat] = useState<ChatState>(emptyChat);
  const [sending, setSending] = useState(false);
  const [busy, setBusy] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const chatRef = useRef(chat);
  chatRef.current = chat;
  const serverRef = useRef(server);
  serverRef.current = server;
  const sendingRef = useRef(sending);
  sendingRef.current = sending;

  const keepState = useCallback((state: SessionState) => {
    setServer({ state, readAt: performance.now() });
  }, []);

  const refreshEvents = useCallback(async () => {
    const events = await client.getEvents(sessionId, syncedSeq(chatRef.current));
    setChat((c) => addEvents(c, events));
  }, [client, sessionId]);

  // Load the session and its log once.
  useEffect(() => {
    const run = { cancelled: false };
    void (async () => {
      try {
        const session = await client.getSession(sessionId);
        const events = await client.getEvents(sessionId, 0);
        if (run.cancelled) return;
        setProblem(session.problem);
        setQuestionIndex(session.state.question_index);
        setQuestions(session.questions);
        setMode(session.mode);
        setJobLevel(session.job_level);
        keepState(session.state);
        setChat((c) => addEvents(c, events));
      } catch (err) {
        if (!run.cancelled) setLoadError(message(err));
      }
    })();
    return () => {
      run.cancelled = true;
    };
  }, [client, sessionId, keepState]);

  // Poll the state. A stage change or the end also brings the new events.
  const loaded = server !== null;
  const ended = server?.state.ended ?? false;
  useEffect(() => {
    if (!loaded || ended) return;
    let inFlight = false;
    const timer = setInterval(() => {
      if (inFlight) return;
      inFlight = true;
      void (async () => {
        try {
          const before = serverRef.current?.state;
          const state = await client.getState(sessionId);
          keepState(state);
          setConnectionError(null);
          if (
            state.stage !== before?.stage ||
            state.ended !== before.ended ||
            state.question_index !== before.question_index
          )
            await refreshEvents();
        } catch (err) {
          setConnectionError(message(err));
        } finally {
          inFlight = false;
        }
      })();
    }, STATE_POLL_MS);
    return () => {
      clearInterval(timer);
    };
  }, [client, sessionId, loaded, ended, keepState, refreshEvents]);

  // When another question opens, by the candidate or by the clock, read its problem.
  const serverQuestion = server?.state.question_index ?? 0;
  useEffect(() => {
    if (!loaded || serverQuestion === questionIndex) return;
    const run = { cancelled: false };
    void (async () => {
      try {
        const session = await client.getSession(sessionId);
        if (run.cancelled) return;
        setProblem(session.problem);
        setQuestionIndex(session.state.question_index);
        setQuestions(session.questions);
        keepState(session.state);
        await refreshEvents();
      } catch (err) {
        if (!run.cancelled) setConnectionError(message(err));
      }
    })();
    return () => {
      run.cancelled = true;
    };
  }, [client, sessionId, loaded, serverQuestion, questionIndex, keepState, refreshEvents]);

  // Nudge the interviewer while the candidate is quiet, so a hint offer can come after the offer
  // time. A failed nudge is tried again at the next one and shows nothing.
  useEffect(() => {
    if (!loaded || ended || mode === "voice") return;
    let inFlight = false;
    const timer = setInterval(() => {
      if (inFlight || !nudgeDue(serverRef.current?.state ?? null, sendingRef.current)) return;
      inFlight = true;
      void (async () => {
        try {
          const nudge = await client.nudge(sessionId);
          keepState(nudge.state);
          if (nudge.offer) await refreshEvents();
        } catch {
          // The state poll reports a server that cannot be reached.
        } finally {
          inFlight = false;
        }
      })();
    }, NUDGE_MS);
    return () => {
      clearInterval(timer);
    };
  }, [client, sessionId, loaded, ended, mode, keepState, refreshEvents]);

  const send = useCallback(
    async (text: string) => {
      setSending(true);
      try {
        const state = await client.sendTurn(sessionId, text, (frame) => {
          setChat((c) => applyFrame(c, frame));
        });
        keepState(state);
        await refreshEvents();
      } catch (err) {
        setChat((c) => addNotice({ ...c, streaming: "" }, message(err)));
      } finally {
        setSending(false);
      }
    },
    [client, sessionId, keepState, refreshEvents],
  );

  const act = useCallback(
    async (run: () => Promise<SessionState>) => {
      setBusy(true);
      try {
        keepState(await run());
        await refreshEvents();
      } catch (err) {
        setChat((c) => addNotice(c, message(err)));
      } finally {
        setBusy(false);
      }
    },
    [keepState, refreshEvents],
  );

  const end = useCallback(
    (beforeEnd?: () => Promise<unknown>) =>
      act(async () => {
        await beforeEnd?.();
        return client.end(sessionId);
      }),
    [act, client, sessionId],
  );

  const nextQuestion = useCallback(
    (beforeNext?: () => Promise<unknown>) =>
      act(async () => {
        await beforeNext?.();
        return client.nextQuestion(sessionId, questionIndex);
      }),
    [act, client, sessionId, questionIndex],
  );

  const notice = useCallback((text: string) => {
    setChat((c) => addNotice(c, text));
  }, []);

  const addLive = useCallback((event: LogEvent) => {
    setChat((c) => addEvents(c, [event]));
  }, []);

  const correct = useCallback(
    async (seq: number, text: string) => {
      try {
        const event = await client.correct(sessionId, seq, text);
        setChat((c) => addEvents(c, [event]));
      } catch (err) {
        setChat((c) => addNotice(c, message(err)));
      }
    },
    [client, sessionId],
  );

  return {
    problem,
    questionIndex,
    questions,
    nextQuestion,
    server,
    chat,
    sending,
    busy,
    connectionError,
    loadError,
    send,
    end,
    notice,
    mode,
    jobLevel,
    addLive,
    keepState,
    correct,
  };
}

/** Re-renders every `intervalMs`, so the timer moves between reads of the state. */
export function useTicker(intervalMs: number, running: boolean): number {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => {
      setNow(performance.now());
    }, intervalMs);
    return () => {
      clearInterval(timer);
    };
  }, [intervalMs, running]);
  return now;
}
