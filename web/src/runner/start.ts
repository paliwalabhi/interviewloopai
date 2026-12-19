// Loaded only when the candidate first runs tests, so the worker stays out of the first page load.
import { TestRunner } from "./runner";

export function startRunner(): TestRunner {
  return new TestRunner(
    () => new Worker(new URL("./worker.ts", import.meta.url), { type: "module" }),
  );
}
