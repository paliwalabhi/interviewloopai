// One test runner for a session, shared by the visible and the hidden tests. Each suite is read
// once, runs are taken one at a time, and each result is recorded against the snapshot it ran on.

import type { Problem, TestSuite } from "../api/schemas";
import { roundTypeOf } from "../app/roundTypes";
import type { RunOptions, RunOutcome } from "./runner";
import { type BrowserTestRun, toTestRun } from "./testRun";

export type Suite = BrowserTestRun["suite"];

/** The part of the API client this needs, so tests can pass a fake. */
export interface SuiteSource {
  getVisibleTests(sessionId: string, question?: number): Promise<TestSuite>;
  getHiddenTests(sessionId: string, question?: number): Promise<TestSuite>;
  sendTestRun(sessionId: string, run: BrowserTestRun): Promise<unknown>;
}

/** The part of a TestRunner this needs. */
export interface RunnerLike {
  run(code: string, tests: string, options: RunOptions): Promise<RunOutcome>;
  dispose(): void;
}

export interface RunSnapshot {
  code: string;
  seq: number;
}

async function startDefault(): Promise<RunnerLike> {
  return (await import("./start")).startRunner();
}

export class SessionTests {
  private readonly sources = new Map<Suite, Promise<string>>();
  private runner: Promise<RunnerLike> | null = null;
  private started: RunnerLike | null = null;
  private queue: Promise<unknown> = Promise.resolve();
  private disposed = false;
  private options: Required<RunOptions> = { packages: [], language: "python", dataSql: "" };

  private readonly api: SuiteSource;
  private readonly sessionId: string;
  private readonly start: () => Promise<RunnerLike>;
  private readonly question: number | undefined;

  /** `question` names the question whose tests run, from 0. Without it, the open one's. */
  constructor(
    api: SuiteSource,
    sessionId: string,
    start: () => Promise<RunnerLike> = startDefault,
    question?: number,
  ) {
    this.api = api;
    this.sessionId = sessionId;
    this.start = start;
    this.question = question;
  }

  /** What runs need from the problem: its packages, language and tables. Known once the
   * session has loaded. */
  setProblem(problem: Pick<Problem, "interview_type" | "packages" | "data_sql">): void {
    this.options = {
      packages: problem.packages,
      language: roundTypeOf(problem).language ?? "python",
      dataSql: problem.data_sql ?? "",
    };
  }

  /** True until Python has been asked to load. */
  get cold(): boolean {
    return this.runner === null;
  }

  /** Runs `suite` on `snapshot` after any run already going, and records a result. */
  run(suite: Suite, snapshot: RunSnapshot): Promise<RunOutcome> {
    const next = this.queue.then(() => this.runNow(suite, snapshot));
    this.queue = next.catch(() => undefined);
    return next;
  }

  dispose(): void {
    this.disposed = true;
    this.started?.dispose();
  }

  private async runNow(suite: Suite, snapshot: RunSnapshot): Promise<RunOutcome> {
    const tests = await this.source(suite);
    this.runner ??= this.start();
    const runner = await this.runner;
    if (this.started !== runner) {
      this.started = runner;
      if (this.disposed) runner.dispose();
    }
    if (this.disposed) return { kind: "error", message: "The runner was closed." };
    const outcome = await runner.run(snapshot.code, tests, this.options);
    // A visible run that was stopped is only shown: the candidate can fix the code and run again.
    if (outcome.kind === "result" || (outcome.kind === "timeout" && suite === "hidden"))
      await this.api.sendTestRun(this.sessionId, toTestRun(outcome, snapshot.seq, suite));
    return outcome;
  }

  private source(suite: Suite): Promise<string> {
    let source = this.sources.get(suite);
    if (!source) {
      const read =
        suite === "visible"
          ? this.api.getVisibleTests(this.sessionId, this.question)
          : this.api.getHiddenTests(this.sessionId, this.question);
      source = read.then((s) => s.source);
      // A failed read is tried again on the next run.
      source.catch(() => this.sources.delete(suite));
      this.sources.set(suite, source);
    }
    return source;
  }
}
