// Messages between the page and the test runner's Web Worker. The worker's replies are checked
// like any other data that crosses a boundary.

import {
  array,
  type Decoded,
  int,
  literal,
  nullable,
  num,
  object,
  str,
  tagged,
} from "../api/decode";

export interface RunRequest {
  id: number;
  /** The candidate's code, run first. */
  code: string;
  /** The test file, run next in the same namespace. */
  tests: string;
  /** Pyodide packages to load first, such as duckdb. Loading counts as load time. */
  packages: readonly string[];
}

export const workerReplyDecoder = tagged("kind", {
  result: object({
    kind: literal("result"),
    id: int,
    passed: int,
    failed: int,
    failures: array(str),
    /** Set when the candidate's code or the tests did not load. No test ran then. */
    error: nullable(str),
    /** Time spent loading Pyodide for this run, 0 once it is loaded. */
    load_ms: num,
    run_ms: num,
  }),
  /** Python has loaded and the candidate's code starts now. The 5 second limit counts from here. */
  started: object({ kind: literal("started"), id: int }),
  load_error: object({ kind: literal("load_error"), id: int, message: str }),
});

export type WorkerReply = Decoded<typeof workerReplyDecoder>;
