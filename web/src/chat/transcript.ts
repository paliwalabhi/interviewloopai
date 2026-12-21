// The chat as the candidate sees it, built from the log and the frames of the reply stream.
// The log is the record: a frame that carries an event adds that event, and nothing else.

import type { Frame, LogEvent } from "../api/schemas";

export interface Notice {
  /** Shown after the event with this seq. */
  afterSeq: number;
  text: string;
}

export interface ChatState {
  events: LogEvent[];
  /** Text from `delta` frames, replaced when the recorded reply arrives. */
  streaming: string;
  notices: Notice[];
}

export type ChatMessage =
  | { key: string; role: "candidate" | "interviewer"; text: string }
  | { key: string; role: "hint"; level: number; text: string }
  | { key: string; role: "hint_offer"; text: string }
  | { key: string; role: "stage"; text: string }
  | { key: string; role: "notice"; text: string }
  | { key: string; role: "streaming"; text: string };

export const emptyChat: ChatState = { events: [], streaming: "", notices: [] };

export function lastSeq(state: ChatState): number {
  return state.events.at(-1)?.seq ?? 0;
}

/**
 * The last seq with every earlier event present. The log is read from here, so an event written
 * during a reply, between two that a frame carried, is still fetched.
 */
export function syncedSeq(state: ChatState): number {
  let seq = 0;
  for (const e of state.events) {
    if (e.seq !== seq + 1) break;
    seq = e.seq;
  }
  return seq;
}

/** Adds events from the log, once each, in seq order. */
export function addEvents(state: ChatState, events: readonly LogEvent[]): ChatState {
  if (events.length === 0) return state;
  const bySeq = new Map(state.events.map((e) => [e.seq, e]));
  for (const e of events) bySeq.set(e.seq, e);
  return { ...state, events: [...bySeq.values()].sort((a, b) => a.seq - b.seq) };
}

export function addNotice(state: ChatState, text: string): ChatState {
  return { ...state, notices: [...state.notices, { afterSeq: lastSeq(state), text }] };
}

export function applyFrame(state: ChatState, frame: Frame): ChatState {
  switch (frame.type) {
    case "accepted":
    case "hint_offered":
    case "hint":
      return addEvents(state, [frame.event]);
    case "interviewer":
    case "withheld":
      return { ...addEvents(state, [frame.event]), streaming: "" };
    case "delta":
      return { ...state, streaming: state.streaming + frame.text };
    case "error":
      return addNotice({ ...state, streaming: "" }, frame.error.message);
    case "done":
      return { ...state, streaming: "" };
  }
}

function messageFor(e: LogEvent, stageNames: ReadonlyMap<string, string>): ChatMessage | null {
  const key = `e${e.seq}`;
  const ev = e.event;
  switch (ev.kind) {
    case "turn":
      return { key, role: ev.speaker, text: ev.text };
    case "hint":
      return { key, role: "hint", level: ev.level, text: ev.text };
    case "probe":
      return ev.topic === "hint_offer"
        ? { key, role: "hint_offer", text: ev.text }
        : { key, role: "interviewer", text: ev.text };
    case "phase_entered":
      return { key, role: "stage", text: `Stage: ${stageNames.get(ev.phase) ?? ev.phase}` };
    case "session_ended":
      return { key, role: "stage", text: "The interview is over." };
    case "code_snapshot":
    case "test_run":
    case "diagram":
    case "stated_number":
    case "integrity_signal":
      return null;
  }
}

export function chatMessages(
  state: ChatState,
  stageNames: ReadonlyMap<string, string>,
): ChatMessage[] {
  const out: ChatMessage[] = [];
  const pending = [...state.notices];
  const flush = (upTo: number): void => {
    while (pending.length > 0 && (pending[0]?.afterSeq ?? Infinity) <= upTo) {
      const n = pending.shift();
      if (n) out.push({ key: `n${out.length}`, role: "notice", text: n.text });
    }
  };
  flush(0);
  for (const e of state.events) {
    const m = messageFor(e, stageNames);
    if (m) out.push(m);
    flush(e.seq);
  }
  flush(Infinity);
  if (state.streaming) out.push({ key: "streaming", role: "streaming", text: state.streaming });
  return out;
}
