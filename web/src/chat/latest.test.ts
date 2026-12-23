import { describe, expect, it } from "vitest";

import { latestFromInterviewer, trailingNotice } from "./latest";
import type { ChatMessage } from "./transcript";

const question: ChatMessage = { key: "1", role: "interviewer", text: "First" };
const hint: ChatMessage = { key: "2", role: "hint", level: 1, text: "Try a queue." };
const answer: ChatMessage = { key: "3", role: "candidate", text: "Right" };
const notice: ChatMessage = { key: "4", role: "notice", text: "A focus change wasn't recorded." };

describe("latestFromInterviewer", () => {
  it("is null before the interviewer has said anything", () => {
    expect(latestFromInterviewer([])).toBeNull();
    expect(latestFromInterviewer([answer, notice])).toBeNull();
  });

  it("is the last line that is not the candidate's, so a question stays while they answer", () => {
    expect(latestFromInterviewer([question, hint, answer])).toEqual(hint);
  });

  it("is not replaced by a notice", () => {
    expect(latestFromInterviewer([question, notice])).toEqual(question);
  });
});

describe("trailingNotice", () => {
  it("is a notice nothing from the interviewer has followed", () => {
    expect(trailingNotice([question, notice, answer])).toBe(notice.text);
    expect(trailingNotice([notice, question])).toBeNull();
    expect(trailingNotice([])).toBeNull();
  });
});
