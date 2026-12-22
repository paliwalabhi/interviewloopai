// The voice socket's frames (docs/api.md, "Voice"). Server frames are checked before use.

import { bool, DecodeError, decode, int, literal, object, str, tagged } from "../api/decode";
import type { Decoded } from "../api/decode";
import { eventDecoder, stateDecoder } from "../api/schemas";

export const SAY_KINDS = [
  "reply",
  "go_on",
  "take_your_time",
  "ask",
  "cut_in",
  "five_minutes",
  "hint_offer",
] as const;

const voiceFrameDecoder = tagged("type", {
  ready: object({ type: literal("ready") }),
  caption: object({ type: literal("caption"), text: str, final: bool }),
  say: object({
    type: literal("say"),
    utterance_id: int,
    text: str,
    kind: literal(...SAY_KINDS),
  }),
  stop: object({ type: literal("stop"), utterance_id: int }),
  event: object({ type: literal("event"), event: eventDecoder }),
  state: object({ type: literal("state"), state: stateDecoder }),
  fallback: object({ type: literal("fallback"), reason: str }),
});

export type VoiceFrame = Decoded<typeof voiceFrameDecoder>;
export type SayFrame = Extract<VoiceFrame, { type: "say" }>;

export function decodeVoiceFrame(text: string): VoiceFrame {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    throw new DecodeError("", "JSON");
  }
  return decode(voiceFrameDecoder, value);
}

/** 24 kHz mono signed 16-bit little-endian audio as samples from -1 to 1. */
export function pcm16ToFloat(bytes: ArrayBuffer): Float32Array<ArrayBuffer> {
  const view = new DataView(bytes);
  const out = new Float32Array(Math.floor(bytes.byteLength / 2));
  for (let i = 0; i < out.length; i += 1) out[i] = view.getInt16(i * 2, true) / 32768;
  return out;
}

export function playedFrame(utteranceId: number, ms: number, done: boolean): string {
  return JSON.stringify({ type: "played", utterance_id: utteranceId, ms: Math.round(ms), done });
}

export function talkedOverFrame(utteranceId: number, ms: number, level: number): string {
  return JSON.stringify({
    type: "talked_over",
    utterance_id: utteranceId,
    ms: Math.round(ms),
    level: Math.round(level * 10_000) / 10_000,
  });
}

export function muteFrame(muted: boolean): string {
  return JSON.stringify({ type: muted ? "mute" : "unmute" });
}
