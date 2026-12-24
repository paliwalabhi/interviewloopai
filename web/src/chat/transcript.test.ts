import { describe, expect, it } from "vitest";

import { addEvents, applyFrame, chatMessages, emptyChat, lastSeq, syncedSeq } from "./transcript";
import { makeState, phase, turn } from "../test/fixtures";

describe("transcript", () => {
  it("shows turns, hints, the hint offer and the end, and no stage changes", () => {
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
    expect(chatMessages(chat).map((m) => [m.role, m.text])).toEqual([
      ["candidate", "Can I get a hint?"],
      ["hint_offer", "Would you like a hint?"],
      ["hint", "Think about locks."],
      ["end", "The interview is over."],
    ]);
  });

  it("marks where the next question starts", () => {
    const chat = addEvents(emptyChat, [
      turn(1, "candidate", "Done with this one."),
      {
        seq: 2,
        event: {
          kind: "question_started",
          at_ms: 2,
          index: 1,
          problem_id: "shared-case",
          reason: "candidate",
        },
      },
      phase(3, "requirements"),
    ]);
    expect(chatMessages(chat).map((m) => [m.role, m.text])).toEqual([
      ["candidate", "Done with this one."],
      ["notice", "Question 2 has started."],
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
    expect(chatMessages(chat).at(-1)).toEqual({
      key: "streaming",
      role: "streaming",
      text: "Go on",
    });
    chat = applyFrame(chat, { type: "interviewer", event: turn(2, "interviewer", "Go on.") });
    expect(chatMessages(chat).map((m) => m.text)).toEqual(["Hi", "Go on."]);
  });

  it("shows the fixed line of a withheld reply", () => {
    let chat = applyFrame(emptyChat, { type: "delta", text: "The answer is" });
    chat = applyFrame(chat, {
      type: "withheld",
      event: turn(2, "interviewer", "Let's keep going."),
      reason: "solution_leak",
    });
    expect(chatMessages(chat).map((m) => m.text)).toEqual(["Let's keep going."]);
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
    expect(chatMessages(chat).map((m) => m.role)).toEqual(["candidate", "notice", "candidate"]);
  });
});

describe("syncedSeq", () => {
  it("stops before a gap, so an event written during a reply is still fetched", () => {
    const chat = addEvents(emptyChat, [turn(1, "candidate", "a"), turn(3, "interviewer", "c")]);
    expect(syncedSeq(chat)).toBe(1);
    expect(lastSeq(chat)).toBe(3);
    expect(syncedSeq(addEvents(chat, [turn(2, "candidate", "b")]))).toBe(3);
  });

  it("shows a corrected turn with its newest words, once, and marks spoken turns as correctable", () => {
    const spoken = (seq: number, text: string, corrects: number | null = null) => ({
      seq,
      event: {
        kind: "turn" as const,
        at_ms: seq * 1000,
        speaker: "candidate" as const,
        text,
        source: "speech" as const,
        corrects,
      },
    });
    const chat = addEvents(emptyChat, [
      spoken(1, "to million cases"),
      turn(2, "interviewer", "How many a second?"),
      spoken(3, "two million cases", 1),
    ]);
    const messages = chatMessages(chat);
    expect(messages.map((m) => [m.role, m.text])).toEqual([
      ["candidate", "two million cases"],
      ["interviewer", "How many a second?"],
    ]);
    expect(messages[0]).toMatchObject({ correctable: 1 });
    const typed = chatMessages(addEvents(emptyChat, [turn(1, "candidate", "typed words")]));
    expect(typed[0]).not.toHaveProperty("correctable");
  });
});
