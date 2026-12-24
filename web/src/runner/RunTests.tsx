// The "Run tests" button and its results. It saves the code first, so the recorded run names the
// snapshot it ran on, then runs the visible tests in Pyodide and records the result.

import { type RefObject, useState } from "react";

import { ApiError } from "../api/client";
import type { SnapshotScheduler } from "../editor/snapshots";
import type { QueryPreview } from "./protocol";
import type { RunOutcome } from "./runner";
import type { SessionTests } from "./suites";

export type Status =
  | { kind: "idle" }
  | { kind: "running"; cold: boolean }
  | { kind: "done"; outcome: RunOutcome }
  | { kind: "failed"; message: string };

export interface RunTestsProps {
  tests: SessionTests;
  snapshots: RefObject<SnapshotScheduler | null>;
  disabled: boolean;
}

export function describe(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong.";
}

export function RunTests({ tests, snapshots, disabled }: RunTestsProps) {
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  const run = async (): Promise<void> => {
    setStatus({ kind: "running", cold: tests.cold });
    try {
      const snapshot = await snapshots.current?.snapshotForRun();
      if (!snapshot) {
        setStatus({
          kind: "failed",
          message: "Your code couldn't be saved, so the tests didn't run.",
        });
        return;
      }
      const outcome = await tests.run("visible", snapshot);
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
      <TestResult status={status} suite="visible" />
    </div>
  );
}

export function TestResult({ status, suite }: { status: Status; suite: "visible" | "hidden" }) {
  const testId = suite === "visible" ? "test-result" : "hidden-result";
  if (status.kind === "idle") return null;
  if (status.kind === "running") {
    return suite === "hidden" ? (
      <p className="test-result" role="status" data-testid={testId}>
        Running the hidden tests on your latest code.
      </p>
    ) : null;
  }
  if (status.kind === "failed") {
    return (
      <p className="test-result test-result-bad" role="status" data-testid={testId}>
        {status.message}
      </p>
    );
  }
  const { outcome } = status;
  if (outcome.kind === "timeout") {
    return (
      <p className="test-result test-result-bad" role="status" data-testid={testId}>
        Your code ran for more than 5 seconds, so it was stopped.
        {suite === "visible" && " Check for an endless loop, then run the tests again."}
      </p>
    );
  }
  if (outcome.kind === "error") {
    return (
      <p className="test-result test-result-bad" role="status" data-testid={testId}>
        {outcome.message}
      </p>
    );
  }
  if (outcome.error !== null) {
    return (
      <div className="test-result test-result-bad" role="status" data-testid={testId}>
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
      data-testid={testId}
      data-passed={outcome.passed}
      data-failed={outcome.failed}
      data-load-ms={outcome.loadMs}
      data-run-ms={outcome.runMs}
    >
      <p>
        {outcome.passed} of {total} {suite} tests passed.
      </p>
      {outcome.failures.length > 0 && (
        <ul className="failures" aria-label="Failed tests">
          {outcome.failures.map((name) => (
            <li key={name}>{name}</li>
          ))}
        </ul>
      )}
      {suite === "visible" && outcome.preview && <QueryResult preview={outcome.preview} />}
    </div>
  );
}

/** The first rows an SQL query returned on the problem's tables, or why it did not run. */
function QueryResult({ preview }: { preview: QueryPreview }) {
  if (preview.error !== null) {
    return (
      <div className="query-result">
        <p>Your query didn't run:</p>
        <pre>{preview.error}</pre>
      </div>
    );
  }
  return (
    <div className="query-result">
      <table aria-label="Query result">
        <thead>
          <tr>
            {preview.columns.map((name, i) => (
              <th key={i}>{name}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {preview.rows.map((row, r) => (
            <tr key={r}>
              {row.map((cell, c) => (
                <td key={c}>{cell ?? "NULL"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {preview.rows.length === 0 && <p>The query returned no rows.</p>}
      {preview.truncated && <p>Only the first 20 rows are shown.</p>}
    </div>
  );
}
