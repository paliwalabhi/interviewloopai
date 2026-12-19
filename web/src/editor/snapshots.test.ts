import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MAX_CODE_CHARS, SnapshotScheduler } from "./snapshots";

function rig() {
  const saved: string[] = [];
  let seq = 10;
  const tooLong: number[] = [];
  const scheduler = new SnapshotScheduler({
    save: (code) => {
      saved.push(code);
      seq += 1;
      return Promise.resolve(seq);
    },
    onTooLong: (chars) => tooLong.push(chars),
  });
  return { scheduler, saved, tooLong };
}

describe("SnapshotScheduler", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("saves once the candidate has paused for 2 seconds", async () => {
    const { scheduler, saved } = rig();
    scheduler.change("a");
    await vi.advanceTimersByTimeAsync(1999);
    expect(saved).toEqual([]);
    await vi.advanceTimersByTimeAsync(1);
    expect(saved).toEqual(["a"]);
  });

  it("waits for the pause after the last change", async () => {
    const { scheduler, saved } = rig();
    scheduler.change("a");
    await vi.advanceTimersByTimeAsync(1500);
    scheduler.change("ab");
    await vi.advanceTimersByTimeAsync(1500);
    expect(saved).toEqual([]);
    await vi.advanceTimersByTimeAsync(500);
    expect(saved).toEqual(["ab"]);
  });

  it("writes no snapshot when the code is unchanged", async () => {
    const { scheduler, saved } = rig();
    scheduler.start("def f(): pass");
    scheduler.change("def f(): pass");
    await vi.advanceTimersByTimeAsync(5000);
    scheduler.change("x");
    scheduler.change("def f(): pass");
    await vi.advanceTimersByTimeAsync(5000);
    expect(saved).toEqual([]);
  });

  it("does not save the same code twice", async () => {
    const { scheduler, saved } = rig();
    scheduler.change("a");
    await vi.advanceTimersByTimeAsync(2000);
    scheduler.change("b");
    scheduler.change("a");
    await vi.advanceTimersByTimeAsync(2000);
    expect(saved).toEqual(["a"]);
  });

  it("saves at once before a test run and gives the snapshot's seq", async () => {
    const { scheduler, saved } = rig();
    scheduler.change("a");
    expect(await scheduler.flush()).toBe(11);
    expect(saved).toEqual(["a"]);
    await vi.advanceTimersByTimeAsync(5000);
    expect(saved).toEqual(["a"]);
    // Unchanged code reuses the last snapshot.
    expect(await scheduler.flush()).toBe(11);
  });

  it("gives null from flush when there is no snapshot to run on", async () => {
    const { scheduler } = rig();
    expect(await scheduler.flush()).toBeNull();
  });

  it("reuses the seq of the snapshot it started from", async () => {
    const { scheduler, saved } = rig();
    scheduler.start("code", 4);
    expect(await scheduler.flush()).toBe(4);
    expect(saved).toEqual([]);
  });

  it("saves the unchanged starter code once when a test run needs a snapshot", async () => {
    const { scheduler, saved } = rig();
    scheduler.start("def f(): ...");
    expect(await scheduler.flush()).toBeNull();
    expect(await scheduler.flush({ force: true })).toBe(11);
    expect(await scheduler.flush({ force: true })).toBe(11);
    expect(saved).toEqual(["def f(): ..."]);
  });

  it("does not send code over the server's limit", async () => {
    const { scheduler, saved, tooLong } = rig();
    scheduler.change("x".repeat(MAX_CODE_CHARS + 1));
    await vi.advanceTimersByTimeAsync(2000);
    expect(saved).toEqual([]);
    expect(tooLong).toEqual([MAX_CODE_CHARS + 1]);
    expect(await scheduler.flush()).toBeNull();
  });

  it("stops saving once stopped", async () => {
    const { scheduler, saved } = rig();
    scheduler.change("a");
    scheduler.stop();
    await vi.advanceTimersByTimeAsync(5000);
    expect(saved).toEqual([]);
  });

  it("keeps a 45 minute session of steady typing under 500 snapshots", async () => {
    const { scheduler, saved } = rig();
    // A keystroke every 250 ms, with a 3 second pause to think after every 40 keystrokes.
    let code = "";
    const end = 45 * 60_000;
    let t = 0;
    let keys = 0;
    while (t < end) {
      code += "x";
      scheduler.change(code);
      keys += 1;
      const step = keys % 40 === 0 ? 3000 : 250;
      await vi.advanceTimersByTimeAsync(step);
      t += step;
    }
    console.log(`steady typing for 45 minutes: ${saved.length} snapshots`);
    expect(saved.length).toBeLessThan(500);
  });
});
