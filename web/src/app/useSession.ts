// Loads one session, keeps its state current by polling the server, and runs the candidate's
// actions. The server owns time and stages; this hook only asks and shows.

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { Problem, SessionState } from "../api/schemas";
import { NUDGE_MS, nudgeDue } from "./nudge";
import {
  addEvents,
  addNotice,
  applyFrame,
  type ChatState,
  emptyChat,
  syncedSeq,
} from "../chat/transcript";

/** How often the state is read for the timer and for stage changes made by the clock. */
export const STATE_POLL_MS = 1000;

export interface ServerState {
  state: SessionState;
  /** `performance.now()` when the state was read. */
  readAt: number;
}

export interface SessionView {
  problem: Problem | null;
  server: ServerState | null;
  chat: ChatState;
  sending: boolean;
  busy: boolean;
  /** A problem reaching the server, shown until the next read works. */
  connectionError: string | null;
  loadError: string | null;
  send: (text: string) => Promise<void>;
  advance: () => Promise<void>;
  /** Ends the interview. `beforeEnd` runs first, such as saving the last code. */
  end: (beforeEnd?: () => Promise<unknown>) => Promise<void>;
  /** Shows a line in the conversation, such as a signal that could not be recorded. */
  notice: (text: string) => void;
}

function message(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong.";
}

export function useSession(client: ApiClient, sessionId: string): SessionView {
  const [problem, setProblem] = useState<Problem | null>(null);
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
          if (state.stage !== before?.stage || state.ended !== before.ended) await refreshEvents();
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

  // Nudge the interviewer while the candidate is quiet, so a hint offer can come after the offer
  // time. A failed nudge is tried again at the next one and shows nothing.
  useEffect(() => {
    if (!loaded || ended) return;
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
  }, [client, sessionId, loaded, ended, keepState, refreshEvents]);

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

  const advance = useCallback(async () => {
    const stage = serverRef.current?.state.stage;
    if (stage) await act(() => client.advance(sessionId, stage));
  }, [act, client, sessionId]);

  const end = useCallback(
    (beforeEnd?: () => Promise<unknown>) =>
      act(async () => {
        await beforeEnd?.();
        return client.end(sessionId);
      }),
    [act, client, sessionId],
  );

  const notice = useCallback((text: string) => {
    setChat((c) => addNotice(c, text));
  }, []);

  return {
    problem,
    server,
    chat,
    sending,
    busy,
    connectionError,
    loadError,
    send,
    advance,
    end,
    notice,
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
