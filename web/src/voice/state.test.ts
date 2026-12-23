import { describe, expect, it } from "vitest";

import { initialVoice, voiceLabel, voiceReducer, type VoiceAction, voiceStatus } from "./state";

function run(...actions: VoiceAction[]) {
  return actions.reduce(voiceReducer, initialVoice);
}

const say = { type: "say", utterance_id: 2, text: "Who are the users?", kind: "reply" } as const;

describe("the voice state", () => {
  it("connects, then listens", () => {
    expect(voiceStatus(initialVoice)).toBe("connecting");
    expect(voiceStatus(run({ type: "ready" }))).toBe("listening");
  });

  it("speaks while a line plays, and listens again when it ends or stops", () => {
    const speaking = run({ type: "ready" }, say);
    expect(voiceStatus(speaking)).toBe("speaking");
    expect(speaking.line?.text).toBe("Who are the users?");
    expect(voiceStatus(voiceReducer(speaking, { type: "line_ended", utterance_id: 2 }))).toBe(
      "listening",
    );
    expect(voiceStatus(voiceReducer(speaking, { type: "stop", utterance_id: 2 }))).toBe(
      "listening",
    );
    // An old line ending changes nothing.
    expect(voiceStatus(voiceReducer(speaking, { type: "line_ended", utterance_id: 1 }))).toBe(
      "speaking",
    );
  });

  it("is off when muted, and listens again on unmute", () => {
    const muted = run({ type: "ready" }, { type: "mute", muted: true });
    expect(voiceStatus(muted)).toBe("off");
    expect(muted.muted).toBe(true);
    expect(voiceStatus(voiceReducer(muted, { type: "mute", muted: false }))).toBe("listening");
  });

  it("is off with the reason after a fallback or a lost connection", () => {
    const fallback = run({ type: "ready" }, { type: "fallback", reason: "Speech stopped." });
    expect(voiceStatus(fallback)).toBe("off");
    expect(fallback.reason).toBe("Speech stopped.");
    const closed = run({ type: "ready" }, { type: "closed", reason: "The connection closed." });
    expect(voiceStatus(closed)).toBe("off");
    expect(closed.reason).toBe("The connection closed.");
  });

  it("shows the words being heard, and keeps the last finals", () => {
    let state = run(
      { type: "ready" },
      { type: "caption", text: "several", final: false },
      { type: "caption", text: "several agents", final: false },
    );
    expect(state.interim).toBe("several agents");
    state = voiceReducer(state, {
      type: "caption",
      text: "Several agents share a case.",
      final: true,
    });
    expect(state.interim).toBe("");
    expect(state.finals).toEqual(["Several agents share a case."]);
    for (let i = 0; i < 5; i += 1) {
      state = voiceReducer(state, { type: "caption", text: `line ${i}`, final: true });
    }
    expect(state.finals).toEqual(["line 2", "line 3", "line 4"]);
  });
});

describe("the microphone level", () => {
  const level = (value: number) => ({ type: "level", level: value }) as const;

  it("follows the microphone", () => {
    expect(voiceReducer(initialVoice, level(0.2)).level).toBe(0.2);
  });

  it.each([
    [{ type: "mute", muted: true }],
    [{ type: "closed", reason: "gone" }],
    [{ type: "fallback", reason: "gone" }],
  ] as const)("drops to nothing on %o", (action) => {
    const heard = voiceReducer(initialVoice, level(0.2));
    expect(voiceReducer(heard, action).level).toBe(0);
  });

  it("stays at nothing while muted", () => {
    const muted = voiceReducer(initialVoice, { type: "mute", muted: true });
    expect(voiceReducer(muted, level(0.2)).level).toBe(0);
  });
});

describe("after voice has failed", () => {
  const muted = voiceReducer(initialVoice, { type: "mute", muted: true });
  const failed = voiceReducer(muted, { type: "fallback", reason: "gone" });

  it("says it is off, not muted", () => {
    expect(voiceLabel(failed)).toBe("Off");
    expect(voiceLabel(muted)).toBe("Muted");
  });

  it("takes no more microphone levels", () => {
    const closed = voiceReducer(initialVoice, { type: "closed", reason: "gone" });
    expect(voiceReducer(closed, { type: "level", level: 0.2 }).level).toBe(0);
  });
});
