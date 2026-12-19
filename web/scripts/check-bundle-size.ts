// Fails the build when the JavaScript the first page load needs is over the budget in
// docs/plans/phase-2.md (Q8): 300 kB gzipped. The editor, the board and Pyodide load later.
import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const BUDGET_BYTES = 300 * 1024;
const dist = join(import.meta.dirname, "..", "dist");
const html = readFileSync(join(dist, "index.html"), "utf8");

// The entry script and every module it preloads are fetched on the first load.
const files = new Set<string>();
for (const match of html.matchAll(/<(?:script[^>]*\ssrc|link[^>]*\shref)="([^"]+\.js)"/g)) {
  if (match[1]) files.add(match[1]);
}
if (files.size === 0) throw new Error("No script found in dist/index.html.");

let total = 0;
for (const file of files) {
  const path = join(dist, file.replace(/^\//, ""));
  const gz = gzipSync(readFileSync(path), { level: 9 }).length;
  total += gz;
  console.log(
    `${file}: ${(statSync(path).size / 1024).toFixed(1)} kB, ${(gz / 1024).toFixed(1)} kB gzipped`,
  );
}
console.log(
  `First load JavaScript: ${(total / 1024).toFixed(1)} kB gzipped (budget ${BUDGET_BYTES / 1024} kB)`,
);
if (total > BUDGET_BYTES) {
  console.error("Over the budget.");
  process.exit(1);
}
