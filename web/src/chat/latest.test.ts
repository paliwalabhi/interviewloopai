import { describe, expect, it } from "vitest";

import { latestFromInterviewer } from "./latest";

describe("latestFromInterviewer", () => {
  it("is null before the interviewer has said anything", () => {
    expect(latestFromInterviewer([])).toBeNull();
    expect(latestFromInterviewer([{ key: "1", role: "candidate", text: "Hi" }])).toBeNull();
  });

  it("is the last line that is not the candidate's, so a question stays while they answer", () => {
    expect(
      latestFromInterviewer([
        { key: "1", role: "interviewer", text: "First" },
        { key: "2", role: "hint", level: 1, text: "Try a queue." },
        { key: "3", role: "candidate", text: "Right" },
      ]),
    ).toEqual({ key: "2", role: "hint", level: 1, text: "Try a queue." });
  });
});
