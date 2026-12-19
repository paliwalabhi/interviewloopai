// The Web Worker that runs the candidate's code and the tests in Pyodide. It loads the pinned
// Pyodide from this site's own /pyodide/ files, never from a CDN, and uses the repository's own
// runner (tools/problem_runner/run_suite.py) so the browser counts tests as CPython does.

import runSuiteSource from "../../../tools/problem_runner/run_suite.py?raw";

import type { RunRequest, WorkerReply } from "./protocol";

interface PyProxy {
  toJs(options: { dict_converter: (entries: Iterable<[string, unknown]>) => unknown }): unknown;
  destroy(): void;
}

interface Pyodide {
  toPy(value: Record<string, string>): {
    get(name: string): (code: string, tests: string) => PyProxy;
  };
  runPython(code: string, options: { globals: unknown }): unknown;
}

interface PyodideModule {
  loadPyodide(options: { indexURL: string }): Promise<Pyodide>;
}

const scope = globalThis as unknown as {
  location: { href: string };
  postMessage(message: WorkerReply): void;
  onmessage: ((e: MessageEvent<RunRequest>) => void) | null;
};

let runSuite: Promise<(code: string, tests: string) => PyProxy> | null = null;

async function load(): Promise<(code: string, tests: string) => PyProxy> {
  const indexURL = new URL("/pyodide/", scope.location.href).href;
  const module = (await import(/* @vite-ignore */ `${indexURL}pyodide.mjs`)) as PyodideModule;
  const pyodide = await module.loadPyodide({ indexURL });
  // A module name other than __main__ keeps the runner's command line entry point from running.
  const globals = pyodide.toPy({ __name__: "run_suite" });
  pyodide.runPython(runSuiteSource, { globals });
  return globals.get("run_suite");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

scope.onmessage = (e) => {
  const { id, code, tests } = e.data;
  void (async () => {
    const loadStart = performance.now();
    const firstLoad = runSuite === null;
    runSuite ??= load();
    let run: (code: string, tests: string) => PyProxy;
    try {
      run = await runSuite;
    } catch (err) {
      runSuite = null;
      scope.postMessage({
        kind: "load_error",
        id,
        message: err instanceof Error ? err.message : "unknown error",
      });
      return;
    }
    const loadMs = firstLoad ? performance.now() - loadStart : 0;
    scope.postMessage({ kind: "started", id });
    const runStart = performance.now();
    const proxy = run(code, tests);
    const result = proxy.toJs({ dict_converter: Object.fromEntries });
    proxy.destroy();
    const runMs = performance.now() - runStart;
    const r = isRecord(result) ? result : {};
    scope.postMessage({
      kind: "result",
      id,
      passed: r.passed as number,
      failed: r.failed as number,
      failures: r.failures as string[],
      error: (r.error ?? null) as string | null,
      load_ms: Math.round(loadMs),
      run_ms: Math.round(runMs),
    });
  })();
};
