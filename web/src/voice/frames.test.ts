import { describe, expect, it } from "vitest";

import { DecodeError } from "../api/decode";
import { decodeVoiceFrame, muteFrame, pcm16ToFloat, playedFrame, talkedOverFrame } from "./frames";

const state = {
  stage: "clarify",
  stage_ends_ms: null,
  session_ends_ms: 2_700_000,
  elapsed_ms: 1_000,
  hints_given: 0,
  hint_offer_open: false,
  hidden_tests_released: false,
  ended: false,
};

describe("voice frames", () => {
  it("reads each frame the server sends", () => {
    const frames = [
      { type: "ready" },
      { type: "caption", text: "several agents", final: false },
      { type: "say", utterance_id: 4, text: "Who are the users?", kind: "reply" },
      { type: "stop", utterance_id: 4 },
      {
        type: "event",
        event: {
          seq: 2,
          event: {
            kind: "turn",
            at_ms: 900,
            speaker: "candidate",
            text: "Hi",
            source: "speech",
            corrects: null,
          },
        },
      },
      { type: "state", state },
      { type: "fallback", reason: "Speech stopped working, so type your answers instead." },
    ];
    const read = frames.map((f) => decodeVoiceFrame(JSON.stringify(f)));
    expect(read.map((f) => f.type)).toEqual([
      "ready",
      "caption",
      "say",
      "stop",
      "event",
      "state",
      "fallback",
    ]);
    const say = read[2];
    expect(say?.type === "say" && say.kind).toBe("reply");
  });

  it("refuses a frame it does not know, a bad field or text that is not JSON", () => {
    expect(() => decodeVoiceFrame('{"type":"dance"}')).toThrow(DecodeError);
    expect(() =>
      decodeVoiceFrame('{"type":"say","utterance_id":"x","text":"a","kind":"reply"}'),
    ).toThrow(DecodeError);
    expect(() => decodeVoiceFrame("not json")).toThrow(DecodeError);
  });

  it("turns 24 kHz signed 16-bit little-endian audio into samples", () => {
    const bytes = new ArrayBuffer(6);
    const view = new DataView(bytes);
    view.setInt16(0, 0, true);
    view.setInt16(2, 16384, true);
    view.setInt16(4, -32768, true);
    expect(Array.from(pcm16ToFloat(bytes))).toEqual([0, 0.5, -1]);
  });

  it("writes the browser's frames as docs/api.md has them", () => {
    expect(JSON.parse(playedFrame(3, 1200.6, true))).toEqual({
      type: "played",
      utterance_id: 3,
      ms: 1201,
      done: true,
    });
    expect(JSON.parse(talkedOverFrame(5, 310, 0.031249))).toEqual({
      type: "talked_over",
      utterance_id: 5,
      ms: 310,
      level: 0.0312,
    });
    expect(JSON.parse(muteFrame(true))).toEqual({ type: "mute" });
    expect(JSON.parse(muteFrame(false))).toEqual({ type: "unmute" });
  });
});
