// What the voice panel shows: whether the interviewer is listening, speaking or off, and the
// words being heard. Built only from the socket's frames and the panel's own actions.

import type { SayFrame } from "./frames";

export type VoiceStatus = "connecting" | "listening" | "speaking" | "off";

/** Finals kept on screen. The log holds them all. */
export const KEEP_FINALS = 3;

export interface VoiceState {
  ready: boolean;
  muted: boolean;
  /** Why voice is off, when the server or the connection said so. */
  reason: string | null;
  line: { utterance_id: number; text: string; kind: SayFrame["kind"] } | null;
  interim: string;
  finals: string[];
  /** The microphone's loudness, 0 to 1, so the candidate can see they are heard. */
  level: number;
}

export const initialVoice: VoiceState = {
  ready: false,
  muted: false,
  reason: null,
  line: null,
  interim: "",
  finals: [],
  level: 0,
};

export type VoiceAction =
  | { type: "ready" }
  | { type: "caption"; text: string; final: boolean }
  | SayFrame
  | { type: "stop"; utterance_id: number }
  | { type: "line_ended"; utterance_id: number }
  | { type: "fallback"; reason: string }
  | { type: "closed"; reason: string }
  | { type: "mute"; muted: boolean }
  | { type: "level"; level: number };

export function voiceReducer(state: VoiceState, action: VoiceAction): VoiceState {
  switch (action.type) {
    case "ready":
      return { ...state, ready: true, reason: null };
    case "caption":
      return action.final
        ? { ...state, interim: "", finals: [...state.finals, action.text].slice(-KEEP_FINALS) }
        : { ...state, interim: action.text };
    case "say":
      return {
        ...state,
        line: { utterance_id: action.utterance_id, text: action.text, kind: action.kind },
      };
    case "stop":
    case "line_ended":
      return state.line?.utterance_id === action.utterance_id ? { ...state, line: null } : state;
    case "fallback":
    case "closed":
      return { ...state, ready: false, line: null, interim: "", level: 0, reason: action.reason };
    case "mute":
      return {
        ...state,
        muted: action.muted,
        interim: action.muted ? "" : state.interim,
        level: action.muted ? 0 : state.level,
      };
    case "level":
      return state.muted || state.reason !== null || state.level === action.level
        ? state
        : { ...state, level: action.level };
  }
}

export function voiceStatus(state: VoiceState): VoiceStatus {
  if (state.reason !== null || state.muted) return "off";
  if (state.line !== null) return "speaking";
  return state.ready ? "listening" : "connecting";
}

const LABELS: Record<VoiceStatus, string> = {
  connecting: "Connecting",
  listening: "Listening",
  speaking: "Speaking",
  off: "Off",
};

/** The status in words. A failure reads as off, even if the microphone was muted first. */
export function voiceLabel(state: VoiceState): string {
  return state.muted && state.reason === null ? "Muted" : LABELS[voiceStatus(state)];
}
