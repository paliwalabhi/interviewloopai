import { afterEach, describe, expect, it, vi } from "vitest";

import { VoiceConnection } from "./connection";
import type { VoiceAction } from "./state";

describe("VoiceConnection", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("says voice is closed when the audio set-up fails, and lets the microphone go", async () => {
    const stop = vi.fn();
    const close = vi.fn(() => Promise.resolve());
    vi.stubGlobal("navigator", {
      mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop }] }) },
    });
    vi.stubGlobal(
      "AudioContext",
      class {
        audioWorklet = { addModule: () => Promise.reject(new Error("no worklet")) };
        close = close;
      },
    );
    const actions: VoiceAction[] = [];
    const link = new VoiceConnection("s1", {
      action: (a) => actions.push(a),
      event: () => undefined,
      state: () => undefined,
    });

    await link.start();

    expect(actions).toEqual([expect.objectContaining({ type: "closed" })]);
    expect(stop).toHaveBeenCalled();
    expect(close).toHaveBeenCalled();
  });
});
