// The "Run tests" button and its results. It saves the code first, so the recorded run names the
// snapshot it ran on, then runs the visible tests in Pyodide and records the result.

import { type RefObject, useEffect, useRef, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { SnapshotScheduler } from "../editor/snapshots";
import type { RunOutcome, TestRunner } from "./runner";
import { toTestRun } from "./testRun";

type Status =
  | { kind: "idle" }
  | { kind: "running"; cold: boolean }
  | { kind: "done"; outcome: RunOutcome }
  | { kind: "failed"; message: string };

export interface RunTestsProps {
  client: ApiClient;
  sessionId: string;
  snapshots: RefObject<SnapshotScheduler | null>;
  disabled: boolean;
}

function describe(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong.";
}

export function RunTests({ client, sessionId, snapshots, disabled }: RunTestsProps) {
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const runner = useRef<TestRunner | null>(null);
  const tests = useRef<string | null>(null);

  useEffect(
    () => () => {
      runner.current?.dispose();
      runner.current = null;
    },
    [],
  );

  const run = async (): Promise<void> => {
    setStatus({ kind: "running", cold: runner.current === null });
    try {
      const snapshot = await snapshots.current?.snapshotForRun();
      if (!snapshot) {
        setStatus({
          kind: "failed",
          message: "Your code couldn't be saved, so the tests didn't run.",
        });
        return;
      }
      tests.current ??= (await client.getVisibleTests(sessionId)).source;
      runner.current ??= (await import("./start")).startRunner();
      const outcome = await runner.current.run(snapshot.code, tests.current);
      if (outcome.kind === "result")
        await client.sendTestRun(sessionId, toTestRun(outcome, snapshot.seq));
      setStatus({ kind: "done", outcome });
    } catch (err) {
      setStatus({ kind: "failed", message: describe(err) });
    }
  };

  const running = status.kind === "running";
  return (
    <div className="run-tests">
      <button type="button" disabled={disabled || running} onClick={() => void run()}>
        {running ? (status.cold ? "Loading Python" : "Running") : "Run tests"}
      </button>
      <TestResult status={status} />
    </div>
  );
}

function TestResult({ status }: { status: Status }) {
  if (status.kind === "idle" || status.kind === "running") return null;
  if (status.kind === "failed") {
    return (
      <p className="test-result test-result-bad" role="status">
        {status.message}
      </p>
    );
  }
  const { outcome } = status;
  if (outcome.kind === "timeout") {
    return (
      <p className="test-result test-result-bad" role="status" data-testid="test-result">
        Your code ran for more than 5 seconds, so it was stopped. Check for an endless loop, then
        run the tests again.
      </p>
    );
  }
  if (outcome.kind === "error") {
    return (
      <p className="test-result test-result-bad" role="status">
        {outcome.message}
      </p>
    );
  }
  if (outcome.error !== null) {
    return (
      <div className="test-result test-result-bad" role="status" data-testid="test-result">
        <p>Your code didn't load, so no test ran.</p>
        <pre>{outcome.error}</pre>
      </div>
    );
  }
  const total = outcome.passed + outcome.failed;
  return (
    <div
      className={
        outcome.failed === 0 ? "test-result test-result-good" : "test-result test-result-bad"
      }
      role="status"
      data-testid="test-result"
      data-passed={outcome.passed}
      data-failed={outcome.failed}
      data-load-ms={outcome.loadMs}
      data-run-ms={outcome.runMs}
    >
      <p>
        {outcome.passed} of {total} visible tests passed.
      </p>
      {outcome.failures.length > 0 && (
        <ul className="failures" aria-label="Failed tests">
          {outcome.failures.map((name) => (
            <li key={name}>{name}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
