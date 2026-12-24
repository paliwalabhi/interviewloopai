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
  | {
      key: string;
      role: "candidate" | "interviewer";
      text: string;
      /** A spoken turn of the candidate's: the seq to send with a correction. */
      correctable?: number;
    }
  | { key: string; role: "hint"; level: number; text: string }
  | { key: string; role: "hint_offer"; text: string }
  | { key: string; role: "end"; text: string }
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

/** The newest words of each corrected turn, by the seq of the turn they replace. */
function corrections(events: readonly LogEvent[]): Map<number, string> {
  const out = new Map<number, string>();
  for (const e of events) {
    if (e.event.kind === "turn" && e.event.corrects !== null)
      out.set(e.event.corrects, e.event.text);
  }
  return out;
}

function messageFor(e: LogEvent, corrected: ReadonlyMap<number, string>): ChatMessage | null {
  const key = `e${e.seq}`;
  const ev = e.event;
  switch (ev.kind) {
    case "turn": {
      // A correction is shown in place of the turn it replaces, never on its own.
      if (ev.corrects !== null) return null;
      const text = corrected.get(e.seq) ?? ev.text;
      return ev.speaker === "candidate" && ev.source === "speech"
        ? { key, role: ev.speaker, text, correctable: e.seq }
        : { key, role: ev.speaker, text };
    }
    case "hint":
      return { key, role: "hint", level: ev.level, text: ev.text };
    case "probe":
      return ev.topic === "hint_offer"
        ? { key, role: "hint_offer", text: ev.text }
        : { key, role: "interviewer", text: ev.text };
    case "session_ended":
      return { key, role: "end", text: "The interview is over." };
    case "question_started":
      return { key, role: "notice", text: `Question ${String(ev.index + 1)} has started.` };
    // Stages are the interviewer's own, so the candidate never sees one.
    case "phase_entered":
    case "code_snapshot":
    case "test_run":
    case "diagram":
    case "stated_number":
    case "integrity_signal":
      return null;
  }
}

export function chatMessages(state: ChatState): ChatMessage[] {
  const out: ChatMessage[] = [];
  const pending = [...state.notices];
  const flush = (upTo: number): void => {
    while (pending.length > 0 && (pending[0]?.afterSeq ?? Infinity) <= upTo) {
      const n = pending.shift();
      if (n) out.push({ key: `n${out.length}`, role: "notice", text: n.text });
    }
  };
  flush(0);
  const corrected = corrections(state.events);
  for (const e of state.events) {
    const m = messageFor(e, corrected);
    if (m) out.push(m);
    flush(e.seq);
  }
  flush(Infinity);
  if (state.streaming) out.push({ key: "streaming", role: "streaming", text: state.streaming });
  return out;
}
