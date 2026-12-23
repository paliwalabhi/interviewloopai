// One test runner for a session, shared by the visible and the hidden tests. Each suite is read
// once, runs are taken one at a time, and each result is recorded against the snapshot it ran on.

import type { TestSuite } from "../api/schemas";
import type { RunOutcome } from "./runner";
import { type BrowserTestRun, toTestRun } from "./testRun";

export type Suite = BrowserTestRun["suite"];

/** The part of the API client this needs, so tests can pass a fake. */
export interface SuiteSource {
  getVisibleTests(sessionId: string): Promise<TestSuite>;
  getHiddenTests(sessionId: string): Promise<TestSuite>;
  sendTestRun(sessionId: string, run: BrowserTestRun): Promise<unknown>;
}

/** The part of a TestRunner this needs. */
export interface RunnerLike {
  run(code: string, tests: string, packages: readonly string[]): Promise<RunOutcome>;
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
  private packages: readonly string[] = [];

  private readonly api: SuiteSource;
  private readonly sessionId: string;
  private readonly start: () => Promise<RunnerLike>;

  constructor(
    api: SuiteSource,
    sessionId: string,
    start: () => Promise<RunnerLike> = startDefault,
  ) {
    this.api = api;
    this.sessionId = sessionId;
    this.start = start;
  }

  /** The Pyodide packages the problem needs, known once the session has loaded. */
  setPackages(packages: readonly string[]): void {
    this.packages = packages;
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
    const outcome = await runner.run(snapshot.code, tests, this.packages);
    if (outcome.kind === "result")
      await this.api.sendTestRun(this.sessionId, toTestRun(outcome, snapshot.seq, suite));
    return outcome;
  }

  private source(suite: Suite): Promise<string> {
    let source = this.sources.get(suite);
    if (!source) {
      const read =
        suite === "visible"
          ? this.api.getVisibleTests(this.sessionId)
          : this.api.getHiddenTests(this.sessionId);
      source = read.then((s) => s.source);
      // A failed read is tried again on the next run.
      source.catch(() => this.sources.delete(suite));
      this.sources.set(suite, source);
    }
    return source;
  }
}
