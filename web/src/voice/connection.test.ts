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

  /** A voice link whose microphone and audio work, and the socket it opened. */
  async function opened(actions: VoiceAction[], stops = [vi.fn()], shut = vi.fn()) {
    const sockets: { onclose: ((event: Partial<CloseEvent>) => void) | null }[] = [];
    vi.stubGlobal("window", { location: new URL("http://127.0.0.1:8000") });
    vi.stubGlobal("navigator", {
      mediaDevices: {
        getUserMedia: () => Promise.resolve({ getTracks: () => stops.map((stop) => ({ stop })) }),
      },
    });
    vi.stubGlobal(
      "AudioContext",
      class {
        audioWorklet = { addModule: () => Promise.resolve() };
        createMediaStreamSource = () => ({ connect: () => undefined });
        close = () => {
          shut();
          return Promise.resolve();
        };
      },
    );
    vi.stubGlobal(
      "AudioWorkletNode",
      class {
        port = {};
      },
    );
    vi.stubGlobal(
      "WebSocket",
      class {
        onclose = null;
        close = () => undefined;
        constructor() {
          sockets.push(this);
        }
      },
    );
    const link = new VoiceConnection("s1", {
      action: (a) => actions.push(a),
      event: () => undefined,
      state: () => undefined,
    });
    await link.start();
    return sockets[0];
  }

  it("shows the server's reason when the spending cap refuses speech", async () => {
    const actions: VoiceAction[] = [];
    const socket = await opened(actions);
    const reason = "The monthly spending cap is reached, so type your answers instead.";

    socket?.onclose?.({ code: 4402, reason });

    expect(actions).toEqual([{ type: "closed", reason }]);
  });

  it("says the connection closed when it drops for any other cause", async () => {
    const actions: VoiceAction[] = [];
    const socket = await opened(actions);

    socket?.onclose?.({ code: 1006, reason: "" });

    expect(actions).toEqual([
      { type: "closed", reason: "The voice connection closed, so type your answers instead." },
    ]);
  });

  it.each([4402, 1000, 1006, 1011, 1012])(
    "lets the microphone and the audio go when the socket closes with code %i",
    async (code) => {
      const stops = [vi.fn(), vi.fn()];
      const shut = vi.fn();
      const socket = await opened([], stops, shut);

      socket?.onclose?.({ code, reason: "" });

      for (const stop of stops) expect(stop).toHaveBeenCalled();
      expect(shut).toHaveBeenCalled();
    },
  );
});
