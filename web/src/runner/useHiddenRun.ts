// Runs the hidden tests in the browser: once when the session releases them, and once more after
// the end if the last code has no run yet.

import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

import type { LogEvent, Problem, SessionState } from "../api/schemas";
import type { SnapshotScheduler } from "../editor/snapshots";
import { hiddenRunDue, unrunSnapshot } from "./hidden";
import { describe, type Status } from "./RunTests";
import type { RunSnapshot, SessionTests } from "./suites";

export function useHiddenRun(
  tests: SessionTests,
  snapshots: RefObject<SnapshotScheduler | null>,
  problem: Problem | null,
  state: SessionState | null,
  events: readonly LogEvent[],
  /** Reads the whole log from the server. */
  readLog: () => Promise<readonly LogEvent[]>,
): Status {
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const asked = useRef({ open: false, atEnd: false });
  // One run at a time, so the run after the end sees what the earlier one recorded.
  const queue = useRef<Promise<void>>(Promise.resolve());

  const enqueue = useCallback(
    (pick: () => Promise<RunSnapshot | null>) => {
      queue.current = queue.current.then(async () => {
        try {
          const snapshot = await pick();
          if (snapshot === null) return;
          setStatus({ kind: "running", cold: tests.cold });
          setStatus({ kind: "done", outcome: await tests.run("hidden", snapshot) });
        } catch (err) {
          setStatus({ kind: "failed", message: describe(err) });
        }
      });
    },
    [tests],
  );

  const due = problem !== null && state !== null && hiddenRunDue(problem, state, events);
  useEffect(() => {
    if (!due || asked.current.open) return;
    asked.current.open = true;
    enqueue(async () => {
      const snapshot = await snapshots.current?.snapshotForRun();
      if (!snapshot) throw new Error("the code was not saved");
      return snapshot;
    });
  }, [due, enqueue, snapshots]);

  const over = state !== null && state.ended && state.hidden_tests_released;
  useEffect(() => {
    if (!over || asked.current.atEnd) return;
    asked.current.atEnd = true;
    // Nothing more can be saved, so the run is on the last code the server has.
    enqueue(async () => unrunSnapshot(await readLog()));
  }, [over, enqueue, readLog]);

  return status;
}
