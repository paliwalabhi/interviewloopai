import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LOAD_TIMEOUT_MS, RUN_TIMEOUT_MS, TestRunner, type WorkerLike } from "./runner";
import type { RunRequest } from "./protocol";

class FakeWorker implements WorkerLike {
  onmessage: ((e: MessageEvent<unknown>) => void) | null = null;
  onerror: ((e: ErrorEvent) => void) | null = null;
  sent: RunRequest[] = [];
  terminated = false;

  postMessage(message: RunRequest): void {
    this.sent.push(message);
  }

  terminate(): void {
    this.terminated = true;
  }

  reply(data: unknown): void {
    this.onmessage?.({ data } as MessageEvent<unknown>);
  }
}

function rig() {
  const workers: FakeWorker[] = [];
  const runner = new TestRunner(() => {
    const w = new FakeWorker();
    workers.push(w);
    return w;
  });
  return { runner, workers };
}

describe("TestRunner", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("sends the code and the tests to the worker and returns the checked result", async () => {
    const { runner, workers } = rig();
    const outcome = runner.run("def f(): pass", "def test_a(): assert True");
    const worker = workers[0];
    expect(worker?.sent).toEqual([
      {
        id: 1,
        code: "def f(): pass",
        tests: "def test_a(): assert True",
        packages: [],
        language: "python",
        data_sql: "",
      },
    ]);
    worker?.reply({
      id: 1,
      kind: "result",
      passed: 2,
      failed: 1,
      failures: ["test_b"],
      error: null,
      load_ms: 4100,
      run_ms: 30,
    });
    await expect(outcome).resolves.toEqual({
      kind: "result",
      passed: 2,
      failed: 1,
      failures: ["test_b"],
      error: null,
      loadMs: 4100,
      runMs: 30,
    });
  });

  it("asks the worker to load the packages a problem needs", () => {
    const { runner, workers } = rig();
    void runner.run("import duckdb", "def test_a(): pass", { packages: ["duckdb"] });
    expect(workers[0]?.sent).toEqual([
      {
        id: 1,
        code: "import duckdb",
        tests: "def test_a(): pass",
        packages: ["duckdb"],
        language: "python",
        data_sql: "",
      },
    ]);
  });

  it("runs an SQL query on the problem's tables and returns its first rows", async () => {
    const { runner, workers } = rig();
    const outcome = runner.run("select 1", "def test_a(): pass", {
      packages: ["duckdb"],
      language: "sql",
      dataSql: "create table t (a int);",
    });
    expect(workers[0]?.sent[0]).toMatchObject({
      language: "sql",
      data_sql: "create table t (a int);",
    });
    const preview = { columns: ["a"], rows: [["1"]], truncated: false, error: null };
    workers[0]?.reply({
      id: 1,
      kind: "result",
      passed: 1,
      failed: 0,
      failures: [],
      error: null,
      load_ms: 0,
      run_ms: 3,
      preview,
    });
    await expect(outcome).resolves.toMatchObject({ kind: "result", passed: 1, preview });
  });

  it("stops an endless loop after 5 seconds and starts a new worker", async () => {
    const { runner, workers } = rig();
    const outcome = runner.run("while True: pass", "");
    workers[0]?.reply({ kind: "started", id: 1 });
    await vi.advanceTimersByTimeAsync(RUN_TIMEOUT_MS - 1);
    expect(workers[0]?.terminated).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    await expect(outcome).resolves.toEqual({ kind: "timeout" });
    expect(workers[0]?.terminated).toBe(true);
    expect(workers).toHaveLength(2);

    // The next run goes to the new worker and works.
    const next = runner.run("x = 1", "def test_a(): pass");
    expect(workers[1]?.sent[0]?.id).toBe(2);
    workers[1]?.reply({
      id: 2,
      kind: "result",
      passed: 1,
      failed: 0,
      failures: [],
      error: null,
      load_ms: 3000,
      run_ms: 5,
    });
    await expect(next).resolves.toMatchObject({ kind: "result", passed: 1 });
  });

  it("does not count loading Python toward the 5 seconds", async () => {
    const { runner, workers } = rig();
    const outcome = runner.run("x = 1", "");
    await vi.advanceTimersByTimeAsync(7000);
    expect(workers[0]?.terminated).toBe(false);
    workers[0]?.reply({ kind: "started", id: 1 });
    await vi.advanceTimersByTimeAsync(100);
    workers[0]?.reply({
      id: 1,
      kind: "result",
      passed: 1,
      failed: 0,
      failures: [],
      error: null,
      load_ms: 7000,
      run_ms: 100,
    });
    await expect(outcome).resolves.toMatchObject({ kind: "result", loadMs: 7000 });
  });

  it("gives up when Python takes too long to load", async () => {
    const { runner, workers } = rig();
    const outcome = runner.run("x = 1", "");
    await vi.advanceTimersByTimeAsync(LOAD_TIMEOUT_MS);
    await expect(outcome).resolves.toEqual({
      kind: "error",
      message: "Python took too long to load.",
    });
    expect(workers[0]?.terminated).toBe(true);
  });

  it("ignores a late answer to a run that already timed out", async () => {
    const { runner, workers } = rig();
    const first = runner.run("while True: pass", "");
    workers[0]?.reply({ kind: "started", id: 1 });
    await vi.advanceTimersByTimeAsync(RUN_TIMEOUT_MS);
    await first;
    const second = runner.run("x = 1", "");
    workers[0]?.reply({
      id: 1,
      kind: "result",
      passed: 9,
      failed: 0,
      failures: [],
      error: null,
      load_ms: 0,
      run_ms: 0,
    });
    workers[1]?.reply({
      id: 2,
      kind: "result",
      passed: 1,
      failed: 0,
      failures: [],
      error: null,
      load_ms: 0,
      run_ms: 0,
    });
    await expect(second).resolves.toMatchObject({ passed: 1 });
  });

  it("reports a message out of shape as an error, not a result", async () => {
    const { runner, workers } = rig();
    const outcome = runner.run("x", "");
    workers[0]?.reply({ id: 1, kind: "result", passed: "all" });
    await expect(outcome).resolves.toMatchObject({ kind: "error" });
  });

  it("reports that Pyodide could not load", async () => {
    const { runner, workers } = rig();
    const outcome = runner.run("x", "");
    workers[0]?.reply({ id: 1, kind: "load_error", message: "network down" });
    await expect(outcome).resolves.toEqual({
      kind: "error",
      message: "Python could not load: network down",
    });
  });

  it("runs one at a time", () => {
    const { runner } = rig();
    void runner.run("a", "");
    expect(() => runner.run("b", "")).toThrow("A run is already going.");
  });
});
