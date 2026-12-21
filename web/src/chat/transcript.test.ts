import { describe, expect, it } from "vitest";

import {
  addEvents,
  applyFrame,
  chatMessages,
  emptyChat,
  lastSeq,
  syncedSeq,
} from "./transcript";
import { makeState, phase, turn } from "../test/fixtures";

const names = new Map([["requirements", "Requirements"]]);

describe("transcript", () => {
  it("shows turns, hints, the hint offer and stage changes from the log", () => {
    const chat = addEvents(emptyChat, [
      phase(1, "requirements"),
      turn(2, "candidate", "Can I get a hint?"),
      {
        seq: 3,
        event: { kind: "probe", at_ms: 3, topic: "hint_offer", text: "Would you like a hint?" },
      },
      { seq: 4, event: { kind: "hint", at_ms: 4, level: 1, text: "Think about locks." } },
      { seq: 5, event: { kind: "code_snapshot", at_ms: 5, language: "python", code: "x" } },
      { seq: 6, event: { kind: "session_ended", at_ms: 6, reason: "candidate" } },
    ]);
    expect(chatMessages(chat, names).map((m) => [m.role, m.text])).toEqual([
      ["stage", "Stage: Requirements"],
      ["candidate", "Can I get a hint?"],
      ["hint_offer", "Would you like a hint?"],
      ["hint", "Think about locks."],
      ["stage", "The interview is over."],
    ]);
  });

  it("adds each event once, in seq order", () => {
    const chat = addEvents(addEvents(emptyChat, [turn(2, "interviewer", "b")]), [
      turn(1, "candidate", "a"),
      turn(2, "interviewer", "b"),
    ]);
    expect(chat.events.map((e) => e.seq)).toEqual([1, 2]);
    expect(lastSeq(chat)).toBe(2);
  });

  it("shows deltas while they stream, then the recorded reply in their place", () => {
    let chat = applyFrame(emptyChat, { type: "accepted", event: turn(1, "candidate", "Hi") });
    chat = applyFrame(chat, { type: "delta", text: "Go " });
    chat = applyFrame(chat, { type: "delta", text: "on" });
    expect(chatMessages(chat, names).at(-1)).toEqual({
      key: "streaming",
      role: "streaming",
      text: "Go on",
    });
    chat = applyFrame(chat, { type: "interviewer", event: turn(2, "interviewer", "Go on.") });
    expect(chatMessages(chat, names).map((m) => m.text)).toEqual(["Hi", "Go on."]);
  });

  it("shows the fixed line of a withheld reply", () => {
    let chat = applyFrame(emptyChat, { type: "delta", text: "The answer is" });
    chat = applyFrame(chat, {
      type: "withheld",
      event: turn(2, "interviewer", "Let's keep going."),
      reason: "solution_leak",
    });
    expect(chatMessages(chat, names).map((m) => m.text)).toEqual(["Let's keep going."]);
  });

  it("shows an error frame as a notice after the turn it followed", () => {
    let chat = applyFrame(emptyChat, { type: "accepted", event: turn(1, "candidate", "Hi") });
    chat = applyFrame(chat, {
      type: "error",
      error: {
        code: "interviewer_failed",
        message: "The interviewer could not answer. Try again.",
      },
    });
    chat = applyFrame(chat, { type: "done", state: makeState() });
    chat = addEvents(chat, [turn(2, "candidate", "Hello again")]);
    expect(chatMessages(chat, names).map((m) => m.role)).toEqual([
      "candidate",
      "notice",
      "candidate",
    ]);
  });
});

describe("syncedSeq", () => {
  it("stops before a gap, so an event written during a reply is still fetched", () => {
    const chat = addEvents(emptyChat, [turn(1, "candidate", "a"), turn(3, "interviewer", "c")]);
    expect(syncedSeq(chat)).toBe(1);
    expect(lastSeq(chat)).toBe(3);
    expect(syncedSeq(addEvents(chat, [turn(2, "candidate", "b")]))).toBe(3);
  });
});
