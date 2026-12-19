// Runs the hidden tests once, on the latest code, as soon as the session releases them, and lets
// the End button run them before the interview ends.

import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

import type { LogEvent, Problem, SessionState } from "../api/schemas";
import type { SnapshotScheduler } from "../editor/snapshots";
import { hiddenRunDue } from "./hidden";
import { describe, type Status } from "./RunTests";
import type { SessionTests } from "./suites";

export interface HiddenRun {
  status: Status;
  /** Starts the hidden run, or returns the one already started. It never rejects. */
  runOnce: () => Promise<void>;
}

export function useHiddenRun(
  tests: SessionTests,
  snapshots: RefObject<SnapshotScheduler | null>,
  problem: Problem | null,
  state: SessionState | null,
  events: readonly LogEvent[],
): HiddenRun {
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const started = useRef<Promise<void> | null>(null);

  const runOnce = useCallback(() => {
    started.current ??= (async () => {
      setStatus({ kind: "running", cold: tests.cold });
      try {
        const snapshot = await snapshots.current?.snapshotForRun();
        if (!snapshot) {
          setStatus({
            kind: "failed",
            message: "Your code couldn't be saved, so the hidden tests didn't run.",
          });
          return;
        }
        setStatus({ kind: "done", outcome: await tests.run("hidden", snapshot) });
      } catch (err) {
        setStatus({ kind: "failed", message: describe(err) });
      }
    })();
    return started.current;
  }, [tests, snapshots]);

  const due = problem !== null && state !== null && hiddenRunDue(problem, state, events);
  useEffect(() => {
    if (due) void runOnce();
  }, [due, runOnce]);

  return { status, runOnce };
}
