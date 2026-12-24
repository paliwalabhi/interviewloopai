// In a session of several questions, runs the hidden tests of each finished coding question once,
// on its last code. The server takes that one run after the question closes (docs/session.md,
// "Questions"), and scoring waits for it. The last question's run after the end is the question's
// own work area's (useHiddenRun).

import { useEffect, useRef } from "react";

import type { ApiClient } from "../api/client";
import type { LogEvent, Problem, Question, SessionState } from "../api/schemas";
import { questionEvents } from "../app/questions";
import { roundTypeOf } from "../app/roundTypes";
import { unrunSnapshot } from "./hidden";
import { SessionTests } from "./suites";

/** The questions before the open one, or before the last after the end, that may need a run. */
export function finishedQuestions(
  questions: readonly Question[],
  state: SessionState | null,
): number[] {
  if (state === null || questions.length < 2) return [];
  const upTo = state.ended ? questions.length - 1 : state.question_index;
  return questions
    .slice(0, upTo)
    .filter((q) => roundTypeOf(q).editor)
    .map((q) => q.index);
}

export function useFinishedHiddenRuns(
  client: ApiClient,
  sessionId: string,
  questions: readonly Question[],
  state: SessionState | null,
  /** The problems seen in this page, by question index, so a run needs no extra read. */
  known: ReadonlyMap<number, Problem>,
  readLog: () => Promise<readonly LogEvent[]>,
): void {
  const tried = useRef(new Set<number>());
  const queue = useRef<Promise<void>>(Promise.resolve());
  const due = finishedQuestions(questions, state).filter((i) => !tried.current.has(i));
  const key = due.join(",");

  useEffect(() => {
    for (const index of due) {
      tried.current.add(index);
      const question = questions[index];
      if (question === undefined) continue;
      queue.current = queue.current.then(async () => {
        try {
          const snapshot = unrunSnapshot(questionEvents(await readLog(), index));
          if (snapshot === null) return;
          const problem =
            known.get(index) ?? (await client.problems()).find((p) => p.id === question.problem_id);
          if (problem === undefined || problem.hidden_tests_stage === null) return;
          const tests = new SessionTests(client, sessionId, undefined, index);
          tests.setProblem(problem);
          try {
            await tests.run("hidden", snapshot);
          } finally {
            tests.dispose();
          }
        } catch {
          // Scoring goes ahead without the run after its wait, so a failure here only loses it.
        }
      });
    }
    // `key` stands for `due`, which is a new array on each render.
  }, [key, client, sessionId, questions, known, readLog]);
}
