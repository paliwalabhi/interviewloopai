import { describe, expect, it } from "vitest";

import type { LogEvent, Question } from "../api/schemas";
import { finishedQuestions } from "../runner/useFinishedHiddenRuns";
import { makeState, phase, turn } from "../test/fixtures";
import { timerView } from "./clock";
import { questionEvents, questionLabel } from "./questions";

const started = (seq: number, index: number): LogEvent => ({
  seq,
  event: {
    kind: "question_started",
    at_ms: seq * 1000,
    index,
    problem_id: "shared-case",
    reason: "candidate",
  },
});

const code = (seq: number): LogEvent => ({
  seq,
  event: { kind: "code_snapshot", at_ms: seq * 1000, language: "python", code: "x = 1\n" },
});

const hiddenRun = (seq: number, codeSeq: number): LogEvent => ({
  seq,
  event: {
    kind: "test_run",
    at_ms: seq * 1000,
    suite: "hidden",
    code_seq: codeSeq,
    passed: 1,
    failed: 0,
    failures: [],
    provenance: "browser",
    outcome: "ran",
  },
});

const questions: Question[] = [
  { index: 0, problem_id: "token-budget", title: "Budget", interview_type: "coding" },
  { index: 1, problem_id: "shared-case", title: "Shared case", interview_type: "design" },
  { index: 2, problem_id: "ds-second-week", title: "Second week", interview_type: "sql" },
];

describe("questionEvents", () => {
  const log = [
    phase(1, "clarify"),
    code(2),
    started(3, 1),
    phase(4, "requirements"),
    hiddenRun(5, 2),
    turn(6, "candidate", "How many agents?"),
  ];

  it("gives each question its own events, as the server cuts them", () => {
    expect(questionEvents(log, 0).map((e) => e.seq)).toEqual([1, 2, 5]);
    expect(questionEvents(log, 1).map((e) => e.seq)).toEqual([4, 6]);
    expect(questionEvents(log, 2)).toEqual([]);
  });

  it("gives a log with no question started to the first question", () => {
    const one = [phase(1, "clarify"), turn(2, "candidate", "Hi")];
    expect(questionEvents(one, 0)).toEqual(one);
  });
});

describe("questionLabel", () => {
  it("numbers the question and names it when there are several", () => {
    expect(questionLabel(questions, 1)).toBe("Question 2 of 3: Shared case");
  });

  it("is null for a session of one question", () => {
    expect(questionLabel(questions.slice(0, 1), 0)).toBeNull();
    expect(questionLabel([], 0)).toBeNull();
  });
});

describe("finishedQuestions", () => {
  it("lists the finished questions that have code, before the open one", () => {
    expect(
      finishedQuestions(questions, makeState({ question_index: 1, question_count: 3 })),
    ).toEqual([0]);
    expect(
      finishedQuestions(questions, makeState({ question_index: 0, question_count: 3 })),
    ).toEqual([]);
  });

  it("leaves the last question to its own work area after the end", () => {
    const over = makeState({ ended: true, question_index: 2, question_count: 3 });
    expect(finishedQuestions(questions, over)).toEqual([0]);
  });

  it("is empty for a session of one question", () => {
    expect(finishedQuestions(questions.slice(0, 1), makeState())).toEqual([]);
  });
});

describe("timerView with several questions", () => {
  it("counts down to the open question's end, when the next one starts", () => {
    const MIN = 60_000;
    const state = makeState({
      question_count: 2,
      question_ends_ms: 45 * MIN,
      session_ends_ms: 100 * MIN,
    });
    expect(timerView(state, 30 * MIN)).toEqual({ leftMs: 15 * MIN, ending: false });
  });
});
