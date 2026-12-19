import { describe, expect, it } from "vitest";

import { FocusTracker, pasteSignal } from "./integrity";

describe("pasteSignal", () => {
  it("sends the length of the paste and never its text", () => {
    expect(pasteSignal(42)).toEqual({ signal: "paste", chars: 42 });
  });
});

describe("FocusTracker", () => {
  it("reports one focus loss with how long the page was away", () => {
    let now = 1000;
    const sent: unknown[] = [];
    const tracker = new FocusTracker(
      () => now,
      (s) => sent.push(s),
    );
    tracker.away();
    now = 4500;
    tracker.back();
    expect(sent).toEqual([{ signal: "focus_loss", duration_ms: 3500 }]);
  });

  it("counts a blur and a hidden tab together as one loss", () => {
    let now = 0;
    const sent: unknown[] = [];
    const tracker = new FocusTracker(
      () => now,
      (s) => sent.push(s),
    );
    tracker.away();
    now = 100;
    tracker.away();
    now = 2000;
    tracker.back();
    tracker.back();
    expect(sent).toEqual([{ signal: "focus_loss", duration_ms: 2000 }]);
  });

  it("ignores a return with no loss before it", () => {
    const sent: unknown[] = [];
    new FocusTracker(
      () => 0,
      (s) => sent.push(s),
    ).back();
    expect(sent).toEqual([]);
  });
});
