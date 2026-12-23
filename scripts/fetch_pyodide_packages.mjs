// Fetch the Pyodide packages that problems may load, and check each against pyodide-lock.json.
//
//   node scripts/fetch_pyodide_packages.mjs [--from URL_OR_DIR] [--lock FILE] [--list FILE] [--out DIR]
//
// Defaults: the release files of the Pyodide that web/package.json pins, its
// pyodide-lock.json, the list in tools/pyodide/packages.json and web/pyodide-packages/.
// Each listed package and every package it depends on is fetched once. A file already in the
// output folder with the right sha256 is kept. A file whose sha256 differs from the lock stops
// the install with exit 1 and is not kept. scripts/task.sh install runs this after npm install.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const pyodideDir = join(root, "web", "node_modules", "pyodide");

function option(name, fallback) {
  const at = process.argv.indexOf(name);
  return at === -1 ? fallback() : process.argv[at + 1];
}

function releaseUrl() {
  const { version } = JSON.parse(readFileSync(join(pyodideDir, "package.json"), "utf8"));
  return `https://cdn.jsdelivr.net/pyodide/v${version}/full/`;
}

const source = option("--from", releaseUrl);
const lockPath = option("--lock", () => join(pyodideDir, "pyodide-lock.json"));
const listPath = option("--list", () => join(root, "tools", "pyodide", "packages.json"));
const outDir = option("--out", () => join(root, "web", "pyodide-packages"));

const lock = JSON.parse(readFileSync(lockPath, "utf8"));
const listed = JSON.parse(readFileSync(listPath, "utf8"));

function fail(message) {
  process.stderr.write(`${message}\n`);
  process.exit(1);
}

/** The listed packages and everything they depend on, each once. */
function withDependencies(names) {
  const seen = new Set();
  const order = [];
  const visit = (name) => {
    if (seen.has(name)) return;
    seen.add(name);
    const entry = lock.packages[name];
    if (!entry) fail(`${name}: not in pyodide-lock.json`);
    for (const dep of entry.depends ?? []) visit(dep);
    order.push(name);
  };
  for (const name of names) visit(name);
  return order;
}

const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");

async function download(fileName) {
  if (!/^https?:\/\//.test(source)) return readFileSync(join(source, fileName));
  const response = await fetch(new URL(fileName, source));
  if (!response.ok) fail(`${fileName}: download failed with HTTP ${response.status}`);
  return Buffer.from(await response.arrayBuffer());
}

mkdirSync(outDir, { recursive: true });
for (const name of withDependencies(listed)) {
  const { file_name: fileName, sha256: expected } = lock.packages[name];
  const target = join(outDir, fileName);
  if (existsSync(target) && sha256(readFileSync(target)) === expected) {
    process.stdout.write(`pyodide package ${name}: ${fileName}: already fetched, sha256 matches\n`);
    continue;
  }
  const bytes = await download(fileName);
  if (sha256(bytes) !== expected) {
    rmSync(target, { force: true });
    fail(`pyodide package ${name}: ${fileName}: sha256 does not match pyodide-lock.json`);
  }
  // Written beside the target first, so an interrupted install never leaves half a file.
  writeFileSync(`${target}.part`, bytes);
  renameSync(`${target}.part`, target);
  process.stdout.write(`pyodide package ${name}: ${fileName}: sha256 matches pyodide-lock.json\n`);
}
