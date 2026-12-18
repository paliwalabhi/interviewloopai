// Run problem tests in Pyodide.
//
//   node tools/pyodide/run.mjs MANIFEST.json [--repeat N]
//
// MANIFEST.json is a list of {name, solution, tests} with file paths. Prints one JSON object:
// {pythonVersion, loadMs, runMs: [ms per repeat], results: {name: result}}.
// The result of each case is the object tools/problem_runner/run_suite.py returns.
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { loadPyodide } from "pyodide";

const here = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const manifestPath = args[0];
const repeatAt = args.indexOf("--repeat");
const repeat = repeatAt === -1 ? 1 : Number(args[repeatAt + 1]);
if (!manifestPath || !Number.isInteger(repeat) || repeat < 1) {
  process.stderr.write("usage: run.mjs MANIFEST.json [--repeat N]\n");
  process.exit(2);
}

const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
const runnerSource = readFileSync(resolve(here, "../problem_runner/run_suite.py"), "utf8");

const loadStart = performance.now();
const pyodide = await loadPyodide();
const loadMs = performance.now() - loadStart;

// A module name other than __main__ keeps the runner's command line entry point from running.
const runnerGlobals = pyodide.toPy({ __name__: "run_suite" });
pyodide.runPython(runnerSource, { globals: runnerGlobals });
const runSuite = runnerGlobals.get("run_suite");

const results = {};
const runMs = [];
for (let i = 0; i < repeat; i++) {
  const start = performance.now();
  for (const item of manifest) {
    const proxy = runSuite(readFileSync(item.solution, "utf8"), readFileSync(item.tests, "utf8"));
    const result = proxy.toJs({ dict_converter: Object.fromEntries });
    result.error ??= null;
    results[item.name] = result;
    proxy.destroy();
  }
  runMs.push(performance.now() - start);
}

process.stdout.write(
  JSON.stringify({
    pythonVersion: pyodide.runPython("import sys; sys.version.split()[0]"),
    loadMs: Math.round(loadMs),
    runMs: runMs.map(Math.round),
    results,
  }) + "\n",
);
