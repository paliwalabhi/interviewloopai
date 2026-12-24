// The work area of one question: the problem, then the editor or the board it needs. The session
// page keys it by the question, so a new question opens on fresh work with its own tests.

import { type RefObject, useCallback, useEffect, useMemo, useState } from "react";

import type { ApiClient } from "../api/client";
import type { LogEvent, Problem, SessionState } from "../api/schemas";
import { Board } from "../board/Board";
import type { DiagramSaver } from "../board/saver";
import { latestScene } from "../board/scene";
import { CodeEditor } from "../editor/CodeEditor";
import { initialCode } from "../editor/latest";
import type { SnapshotScheduler } from "../editor/snapshots";
import { RunTests, TestResult } from "../runner/RunTests";
import { SessionTests } from "../runner/suites";
import { useHiddenRun } from "../runner/useHiddenRun";
import { questionEvents } from "./questions";
import { roundTypeOf } from "./roundTypes";

export function QuestionWork({
  client,
  sessionId,
  problem,
  question,
  events,
  state,
  ended,
  snapshots,
  board,
  readLog,
}: {
  client: ApiClient;
  sessionId: string;
  problem: Problem;
  /** The question's index for the test routes, or undefined in a session of one question. */
  question: number | undefined;
  /** This question's events. */
  events: readonly LogEvent[];
  /** The state, when it is this question's. */
  state: SessionState | null;
  ended: boolean;
  snapshots: RefObject<SnapshotScheduler | null>;
  board: RefObject<DiagramSaver | null>;
  /** Reads the whole log from the server. */
  readLog: () => Promise<readonly LogEvent[]>;
}) {
  const [tests] = useState(() => {
    const made = new SessionTests(client, sessionId, undefined, question);
    made.setProblem(problem);
    return made;
  });
  useEffect(
    () => () => {
      tests.dispose();
    },
    [tests],
  );
  const readQuestionLog = useCallback(
    async () => questionEvents(await readLog(), question ?? 0),
    [readLog, question],
  );
  const hidden = useHiddenRun(tests, snapshots, problem, state, events, readQuestionLog);

  // Read once, when the question opens; later work comes from the editor and the board.
  const initial = useMemo(() => initialCode(problem, events), [problem]);
  const initialDrawing = useMemo(() => latestScene(events), [problem]);
  const kind = roundTypeOf(problem);

  return (
    <>
      <details className="statement" open>
        <summary>The problem</summary>
        <p>{problem.statement}</p>
      </details>
      {problem.data_sql !== null && (
        <details className="tables" open>
          <summary>The tables</summary>
          <section aria-label="Tables">
            <pre>{problem.data_sql}</pre>
          </section>
        </details>
      )}
      {kind.editor && (
        <div className="code-pane">
          <CodeEditor
            client={client}
            sessionId={sessionId}
            initial={initial}
            readOnly={ended}
            snapshots={snapshots}
            language={kind.language ?? "python"}
          />
          <RunTests tests={tests} snapshots={snapshots} disabled={ended} />
          <TestResult status={hidden} suite="hidden" />
        </div>
      )}
      {kind.board && (
        <Board
          client={client}
          sessionId={sessionId}
          initialScene={initialDrawing}
          readOnly={ended}
          saver={board}
        />
      )}
    </>
  );
}
