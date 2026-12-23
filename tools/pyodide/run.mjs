// Run problem tests in Pyodide.
//
//   node tools/pyodide/run.mjs MANIFEST.json [--repeat N]
//
// MANIFEST.json is a list of {name, solution, tests, packages?, language?, data?} with file
// paths. An SQL case has language "sql" and data, the path of its data.sql. Prints one JSON
// object: {pythonVersion, packages, loadMs, runMs: [ms per repeat], results: {name: result}}.
// Packages load from web/pyodide-packages/, the files scripts/task.sh install fetched and
// checked against Pyodide's lock, as the browser loads them. Nothing is fetched from the network.
// The result of each case is the object tools/problem_runner/run_suite.py returns.
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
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

const packages = [...new Set(manifest.flatMap((item) => item.packages ?? []))].sort();

/** The wheel files for the packages, and what they depend on, from Pyodide's lock. */
function wheelPaths(names) {
  const lockPath = resolve(here, "node_modules", "pyodide", "pyodide-lock.json");
  const lock = JSON.parse(readFileSync(lockPath, "utf8"));
  const folder = resolve(here, "..", "..", "web", "pyodide-packages");
  const paths = new Set();
  const visit = (name) => {
    const entry = lock.packages[name];
    if (!entry) throw new Error(`${name}: not in pyodide-lock.json`);
    const path = join(folder, entry.file_name);
    if (paths.has(path)) return;
    for (const dep of entry.depends ?? []) visit(dep);
    if (!existsSync(path)) throw new Error(`${path} is missing. Run scripts/task.sh install.`);
    paths.add(path);
  };
  for (const name of names) visit(name);
  return [...paths];
}

const loadStart = performance.now();
const pyodide = await loadPyodide();
if (packages.length > 0) {
  await pyodide.loadPackage(wheelPaths(packages), { messageCallback: () => {} });
}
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
    const proxy = runSuite(
      readFileSync(item.solution, "utf8"),
      readFileSync(item.tests, "utf8"),
      item.language ?? "python",
      item.data ? readFileSync(item.data, "utf8") : "",
    );
    const result = proxy.toJs({ dict_converter: Object.fromEntries });
    result.error ??= null;
    // Python's None reaches JavaScript as undefined, which JSON would drop.
    if (result.preview) result.preview.error ??= null;
    results[item.name] = result;
    proxy.destroy();
  }
  runMs.push(performance.now() - start);
}

process.stdout.write(
  JSON.stringify({
    pythonVersion: pyodide.runPython("import sys; sys.version.split()[0]"),
    packages,
    loadMs: Math.round(loadMs),
    runMs: runMs.map(Math.round),
    results,
  }) + "\n",
);
