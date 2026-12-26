import { describe, expect, it } from "vitest";

import type { RunOptions, RunOutcome } from "./runner";
import { SessionTests, type SuiteSource } from "./suites";

const pass: RunOutcome = {
  kind: "result",
  passed: 2,
  failed: 0,
  failures: [],
  error: null,
  loadMs: 1,
  runMs: 1,
};

class FakeRunner {
  runs: { code: string; tests: string; options: RunOptions }[] = [];
  disposed = false;
  private readonly waiting: ((o: RunOutcome) => void)[] = [];

  run(code: string, tests: string, options: RunOptions): Promise<RunOutcome> {
    if (this.waiting.length > 0) throw new Error("A run is already going.");
    this.runs.push({ code, tests, options });
    return new Promise((resolve) => this.waiting.push(resolve));
  }

  finish(outcome: RunOutcome = pass): void {
    this.waiting.shift()?.(outcome);
  }

  dispose(): void {
    this.disposed = true;
  }
}

function rig() {
  const runner = new FakeRunner();
  const reads: string[] = [];
  const recorded: unknown[] = [];
  let starts = 0;
  const source: SuiteSource = {
    getVisibleTests: (sid) => {
      reads.push(`visible ${sid}`);
      return Promise.resolve({ suite: "visible", language: "python", source: "VISIBLE" });
    },
    getHiddenTests: (sid) => {
      reads.push(`hidden ${sid}`);
      return Promise.resolve({ suite: "hidden", language: "python", source: "HIDDEN" });
    },
    sendTestRun: (_sid, run) => {
      recorded.push(run);
      return Promise.resolve(undefined);
    },
  };
  const tests = new SessionTests(source, "s1", () => {
    starts += 1;
    return Promise.resolve(runner);
  });
  return { tests, runner, reads, recorded, starts: () => starts };
}

const settle = () => new Promise((r) => setTimeout(r, 0));

describe("SessionTests", () => {
  it("runs a suite on a snapshot and records the run under that suite", async () => {
    const { tests, runner, recorded } = rig();
    const done = tests.run("hidden", { code: "x = 1", seq: 7 });
    await settle();
    expect(runner.runs).toEqual([
      {
        code: "x = 1",
        tests: "HIDDEN",
        options: { packages: [], language: "python", dataSql: "" },
      },
    ]);
    runner.finish();
    expect(await done).toEqual(pass);
    expect(recorded).toEqual([
      { suite: "hidden", code_seq: 7, passed: 2, failed: 0, failures: [], outcome: "ran" },
    ]);
  });

  it("runs with the packages the problem needs, once they are known", async () => {
    const { tests, runner } = rig();
    tests.setProblem({ interview_type: "coding", packages: ["duckdb"], data_sql: null });
    const done = tests.run("visible", { code: "import duckdb", seq: 3 });
    await settle();
    expect(runner.runs).toEqual([
      {
        code: "import duckdb",
        tests: "VISIBLE",
        options: { packages: ["duckdb"], language: "python", dataSql: "" },
      },
    ]);
    runner.finish();
    await done;
  });

  it("runs an SQL problem's query in SQL on its tables", async () => {
    const { tests, runner } = rig();
    tests.setProblem({ interview_type: "sql", packages: ["duckdb"], data_sql: "create table t;" });
    const done = tests.run("visible", { code: "select 1", seq: 4 });
    await settle();
    expect(runner.runs[0]?.options).toEqual({
      packages: ["duckdb"],
      language: "sql",
      dataSql: "create table t;",
    });
    runner.finish();
    await done;
  });

  it("reads each suite once and starts one runner for both", async () => {
    const { tests, runner, reads, starts } = rig();
    for (const suite of ["visible", "visible", "hidden"] as const) {
      const done = tests.run(suite, { code: "c", seq: 1 });
      await settle();
      runner.finish();
      await done;
    }
    expect(reads).toEqual(["visible s1", "hidden s1"]);
    expect(starts()).toBe(1);
  });

  it("queues a run that is asked for while another is going", async () => {
    const { tests, runner } = rig();
    const first = tests.run("visible", { code: "a", seq: 1 });
    const second = tests.run("hidden", { code: "b", seq: 2 });
    await settle();
    expect(runner.runs.map((r) => r.code)).toEqual(["a"]);
    runner.finish();
    await first;
    await settle();
    expect(runner.runs.map((r) => r.code)).toEqual(["a", "b"]);
    runner.finish();
    await second;
  });

  it("records a hidden run that timed out", async () => {
    const { tests, runner, recorded } = rig();
    const done = tests.run("hidden", { code: "c", seq: 1 });
    await settle();
    runner.finish({ kind: "timeout" });
    expect(await done).toEqual({ kind: "timeout" });
    expect(recorded).toMatchObject([{ suite: "hidden", code_seq: 1, outcome: "timeout" }]);
  });

  it.each([
    ["visible", { kind: "timeout" }],
    ["hidden", { kind: "error", message: "Python took too long to load." }],
  ] as const)("records nothing for a %s run that ends as %o", async (suite, outcome) => {
    const { tests, runner, recorded } = rig();
    const done = tests.run(suite, { code: "c", seq: 1 });
    await settle();
    runner.finish(outcome);
    expect(await done).toEqual(outcome);
    expect(recorded).toEqual([]);
  });

  it("says whether Python is loaded, and closes its runner", async () => {
    const { tests, runner } = rig();
    expect(tests.cold).toBe(true);
    const done = tests.run("hidden", { code: "c", seq: 1 });
    await settle();
    runner.finish();
    await done;
    expect(tests.cold).toBe(false);
    tests.dispose();
    expect(runner.disposed).toBe(true);
  });
});
