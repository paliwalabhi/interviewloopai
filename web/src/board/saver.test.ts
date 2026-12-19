import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DiagramSaver } from "./saver";

function rig(save?: () => Promise<unknown>) {
  const saved: unknown[] = [];
  const tooLarge: number[] = [];
  const errors: unknown[] = [];
  const saver = new DiagramSaver({
    save: (scene) => {
      saved.push(scene);
      return save ? save() : Promise.resolve();
    },
    onTooLarge: (bytes) => tooLarge.push(bytes),
    onError: (err) => errors.push(err),
  });
  return { saver, saved, tooLarge, errors };
}

describe("DiagramSaver", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("saves once the drawing has stopped changing for 3 seconds", async () => {
    const { saver, saved } = rig();
    saver.change("k1", () => ({ n: 1 }));
    await vi.advanceTimersByTimeAsync(2000);
    saver.change("k2", () => ({ n: 2 }));
    await vi.advanceTimersByTimeAsync(2999);
    expect(saved).toEqual([]);
    await vi.advanceTimersByTimeAsync(1);
    expect(saved).toEqual([{ n: 2 }]);
  });

  it("writes nothing for a change that leaves the drawing as it was", async () => {
    const { saver, saved } = rig();
    saver.start("k0");
    saver.change("k0", () => ({ n: 0 }));
    await vi.advanceTimersByTimeAsync(3000);
    expect(saved).toEqual([]);
    saver.change("k1", () => ({ n: 1 }));
    await vi.advanceTimersByTimeAsync(3000);
    saver.change("k1", () => ({ n: 1 }));
    await vi.advanceTimersByTimeAsync(3000);
    expect(saved).toEqual([{ n: 1 }]);
  });

  it("saves on time when changes that touch no element keep coming", async () => {
    // Excalidraw reports a selection, a scroll or a cursor move as a change with the same key.
    const { saver, saved } = rig();
    saver.change("k1", () => ({ n: 1 }));
    for (let i = 0; i < 6; i++) {
      await vi.advanceTimersByTimeAsync(500);
      saver.change("k1", () => ({ n: 1 }));
    }
    expect(saved).toEqual([{ n: 1 }]);
  });

  it("does not start a wait for a change that leaves the saved drawing as it is", async () => {
    const { saver, saved } = rig();
    saver.change("k1", () => ({ n: 1 }));
    await saver.flush();
    saver.change("k1", () => ({ n: 1 }));
    await vi.advanceTimersByTimeAsync(3000);
    expect(saved).toEqual([{ n: 1 }]);
  });

  it("refuses a drawing over 1 MB with a message and sends nothing", async () => {
    const { saver, saved, tooLarge } = rig();
    saver.change("big", () => ({ t: "x".repeat(1_000_000) }));
    await vi.advanceTimersByTimeAsync(3000);
    expect(saved).toEqual([]);
    expect(tooLarge).toEqual([1_000_009]);
  });

  it("saves at once on flush, and not again after", async () => {
    const { saver, saved } = rig();
    saver.change("k1", () => ({ n: 1 }));
    await saver.flush();
    expect(saved).toEqual([{ n: 1 }]);
    await vi.advanceTimersByTimeAsync(3000);
    await saver.flush();
    expect(saved).toEqual([{ n: 1 }]);
  });

  it("tries again on the next flush after a failed save", async () => {
    let fail = true;
    const { saver, saved, errors } = rig(() =>
      fail ? Promise.reject(new Error("down")) : Promise.resolve(),
    );
    saver.change("k1", () => ({ n: 1 }));
    await saver.flush();
    expect(errors).toHaveLength(1);
    fail = false;
    await saver.flush();
    expect(saved).toEqual([{ n: 1 }, { n: 1 }]);
  });

  it("builds the scene only when it saves, and reports how long the save took", async () => {
    const times: number[] = [];
    const build = vi.fn(() => ({ n: 1 }));
    const saver = new DiagramSaver({
      save: () => Promise.resolve(),
      onTooLarge: () => undefined,
      onSaved: (ms) => times.push(ms),
    });
    saver.change("k1", build);
    saver.change("k1", build);
    expect(build).not.toHaveBeenCalled();
    await saver.flush();
    expect(build).toHaveBeenCalledTimes(1);
    expect(times).toHaveLength(1);
    expect(times[0]).toBeGreaterThanOrEqual(0);
  });

  it("does nothing after stop", async () => {
    const { saver, saved } = rig();
    saver.change("k1", () => ({ n: 1 }));
    saver.stop();
    await vi.advanceTimersByTimeAsync(3000);
    expect(saved).toEqual([]);
  });
});
