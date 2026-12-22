import { describe, expect, it } from "vitest";

import { chatPasteSignal, FocusTracker, pastedLength, pasteSignal } from "./integrity";

describe("pasteSignal", () => {
  it("sends the length of the paste and never its text", () => {
    expect(pasteSignal(42)).toEqual({ signal: "paste", chars: 42 });
  });
});

describe("pastedLength", () => {
  it("counts the pasted text, whatever the editor did to it", () => {
    expect(pastedLength("\nx = 1", 7)).toBe(6);
  });

  it("falls back to the inserted range when the browser gives no text", () => {
    expect(pastedLength(undefined, 7)).toBe(7);
    expect(pastedLength("", 3)).toBe(3);
    expect(pastedLength(undefined, undefined)).toBe(0);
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

describe("chatPasteSignal", () => {
  it("sends the length of a paste into the chat and not the text", () => {
    const signal = chatPasteSignal("My design keeps one queue per case.");
    expect(signal).toEqual({ signal: "paste", chars: 35 });
    expect(JSON.stringify(signal)).not.toContain("queue");
  });

  it("sends nothing for an empty paste", () => {
    expect(chatPasteSignal("")).toBeNull();
    expect(chatPasteSignal(undefined)).toBeNull();
  });
});
