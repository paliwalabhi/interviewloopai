// Runs the visible tests in a Web Worker and stops a run that takes more than 5 seconds by
// ending the worker and starting a new one (decision D6: no SharedArrayBuffer, no special headers).

import { DecodeError, decode } from "../api/decode";
import { type QueryPreview, type RunRequest, workerReplyDecoder } from "./protocol";

export const RUN_TIMEOUT_MS = 5000;

/** How long loading Python may take before the run is given up. Loading is not the code's time. */
export const LOAD_TIMEOUT_MS = 60_000;

/** The part of a Worker the runner uses, so tests can pass a fake. */
export interface WorkerLike {
  onmessage: ((e: MessageEvent<unknown>) => void) | null;
  onerror: ((e: ErrorEvent) => void) | null;
  postMessage(message: RunRequest): void;
  terminate(): void;
}

/** What a run needs besides the code and the tests. */
export interface RunOptions {
  /** Pyodide packages to load first, such as duckdb. */
  packages?: readonly string[];
  /** "sql" runs the code as a query on DuckDB, on `dataSql`. */
  language?: "python" | "sql";
  dataSql?: string;
}

export type RunOutcome =
  | {
      kind: "result";
      passed: number;
      failed: number;
      failures: string[];
      error: string | null;
      loadMs: number;
      runMs: number;
      /** An SQL run's first rows or its error. Absent for Python. */
      preview?: QueryPreview;
    }
  | { kind: "timeout" }
  | { kind: "error"; message: string };

interface Pending {
  id: number;
  resolve: (outcome: RunOutcome) => void;
  timer: ReturnType<typeof setTimeout>;
}

export class TestRunner {
  private readonly makeWorker: () => WorkerLike;
  private readonly timeoutMs: number;
  private worker: WorkerLike;
  private nextId = 1;
  private pending: Pending | null = null;

  private readonly loadTimeoutMs: number;

  constructor(
    makeWorker: () => WorkerLike,
    timeoutMs = RUN_TIMEOUT_MS,
    loadTimeoutMs = LOAD_TIMEOUT_MS,
  ) {
    this.makeWorker = makeWorker;
    this.timeoutMs = timeoutMs;
    this.loadTimeoutMs = loadTimeoutMs;
    this.worker = this.start();
  }

  get busy(): boolean {
    return this.pending !== null;
  }

  run(code: string, tests: string, options: RunOptions = {}): Promise<RunOutcome> {
    const request = {
      code,
      tests,
      packages: options.packages ?? [],
      language: options.language ?? "python",
      data_sql: options.dataSql ?? "",
    };
    if (this.pending) throw new Error("A run is already going.");
    const id = this.nextId++;
    return new Promise<RunOutcome>((resolve) => {
      const timer = setTimeout(() => {
        this.restart();
        this.finish(id, { kind: "error", message: "Python took too long to load." });
      }, this.loadTimeoutMs);
      this.pending = { id, resolve, timer };
      this.worker.postMessage({ id, ...request });
    });
  }

  dispose(): void {
    if (this.pending)
      this.finish(this.pending.id, { kind: "error", message: "The runner was closed." });
    this.worker.terminate();
  }

  private start(): WorkerLike {
    const worker = this.makeWorker();
    worker.onmessage = (e) => {
      this.receive(e.data);
    };
    worker.onerror = () => {
      const id = this.pending?.id;
      this.restart();
      if (id !== undefined) this.finish(id, { kind: "error", message: "The test runner stopped." });
    };
    return worker;
  }

  private restart(): void {
    this.worker.onmessage = null;
    this.worker.onerror = null;
    this.worker.terminate();
    this.worker = this.start();
  }

  private receive(data: unknown): void {
    let reply;
    try {
      reply = decode(workerReplyDecoder, data);
    } catch (err) {
      if (!(err instanceof DecodeError)) throw err;
      const id = this.pending?.id;
      if (id !== undefined) {
        this.finish(id, { kind: "error", message: "The test runner's answer was not understood." });
      }
      return;
    }
    if (reply.kind === "started") {
      const pending = this.pending;
      if (pending?.id !== reply.id) return;
      clearTimeout(pending.timer);
      pending.timer = setTimeout(() => {
        this.restart();
        this.finish(reply.id, { kind: "timeout" });
      }, this.timeoutMs);
      return;
    }
    if (reply.kind === "load_error") {
      this.finish(reply.id, { kind: "error", message: `Python could not load: ${reply.message}` });
      return;
    }
    this.finish(reply.id, {
      kind: "result",
      passed: reply.passed,
      failed: reply.failed,
      failures: reply.failures,
      error: reply.error,
      loadMs: reply.load_ms,
      runMs: reply.run_ms,
      ...(reply.preview ? { preview: reply.preview } : {}),
    });
  }

  /** Settles the run with this id. An answer to a run that already ended is ignored. */
  private finish(id: number, outcome: RunOutcome): void {
    const pending = this.pending;
    if (pending?.id !== id) return;
    clearTimeout(pending.timer);
    this.pending = null;
    pending.resolve(outcome);
  }
}
