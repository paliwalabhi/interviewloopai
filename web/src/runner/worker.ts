// The Web Worker that runs the candidate's code and the tests in Pyodide. It loads the pinned
// Pyodide from this site's own /pyodide/ files, never from a CDN, and uses the repository's own
// runner (tools/problem_runner/run_suite.py) so the browser counts tests as CPython does.
// Packages a problem names, such as duckdb, load from the same /pyodide/ before the run starts.

import runSuiteSource from "../../../tools/problem_runner/run_suite.py?raw";

import type { QueryPreview, RunRequest, WorkerReply } from "./protocol";

interface PyProxy {
  toJs(options: { dict_converter: (entries: Iterable<[string, unknown]>) => unknown }): unknown;
  destroy(): void;
}

interface Pyodide {
  toPy(value: Record<string, string>): {
    get(name: string): RunSuite;
  };
  runPython(code: string, options: { globals: unknown }): unknown;
  loadPackage(names: string[]): Promise<unknown>;
}

interface PyodideModule {
  loadPyodide(options: { indexURL: string }): Promise<Pyodide>;
}

const scope = globalThis as unknown as {
  location: { href: string };
  postMessage(message: WorkerReply): void;
  onmessage: ((e: MessageEvent<RunRequest>) => void) | null;
};

type RunSuite = (code: string, tests: string, language: string, dataSql: string) => PyProxy;

interface Loaded {
  pyodide: Pyodide;
  run: RunSuite;
}

let loading: Promise<Loaded> | null = null;
/** Packages already loaded into this worker's Python. */
const loadedPackages = new Set<string>();

async function load(): Promise<Loaded> {
  const indexURL = new URL("/pyodide/", scope.location.href).href;
  const module = (await import(/* @vite-ignore */ `${indexURL}pyodide.mjs`)) as PyodideModule;
  const pyodide = await module.loadPyodide({ indexURL });
  // A module name other than __main__ keeps the runner's command line entry point from running.
  const globals = pyodide.toPy({ __name__: "run_suite" });
  pyodide.runPython(runSuiteSource, { globals });
  return { pyodide, run: globals.get("run_suite") };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

/** An SQL run's preview as JSON: Python's None arrives as undefined, which becomes null. */
function previewOf(value: unknown): QueryPreview | null {
  if (!isRecord(value)) return null;
  const rows = Array.isArray(value.rows) ? (value.rows as (string | undefined)[][]) : [];
  return {
    columns: value.columns as string[],
    rows: rows.map((row) => row.map((cell) => cell ?? null)),
    truncated: value.truncated as boolean,
    error: (value.error ?? null) as string | null,
  };
}

scope.onmessage = (e) => {
  const { id, code, tests, packages, language, data_sql: dataSql } = e.data;
  void (async () => {
    const loadStart = performance.now();
    const missing = packages.filter((name) => !loadedPackages.has(name));
    const firstLoad = loading === null || missing.length > 0;
    loading ??= load();
    const loadError = (err: unknown): void => {
      scope.postMessage({
        kind: "load_error",
        id,
        message: err instanceof Error ? err.message : "unknown error",
      });
    };
    let loaded: Loaded;
    try {
      loaded = await loading;
    } catch (err) {
      loading = null;
      loadError(err);
      return;
    }
    if (missing.length > 0) {
      try {
        await loaded.pyodide.loadPackage(missing);
      } catch (err) {
        loadError(err);
        return;
      }
      for (const name of missing) loadedPackages.add(name);
    }
    const run = loaded.run;
    const loadMs = firstLoad ? performance.now() - loadStart : 0;
    scope.postMessage({ kind: "started", id });
    const runStart = performance.now();
    const proxy = run(code, tests, language, dataSql);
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
      preview: previewOf(r.preview),
    });
  })();
};
