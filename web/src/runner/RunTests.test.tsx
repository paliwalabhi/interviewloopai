import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { RunOutcome } from "./runner";
import { TestResult } from "./RunTests";

const result = (preview?: unknown): RunOutcome =>
  ({
    kind: "result",
    passed: 1,
    failed: 1,
    failures: ["test_b"],
    error: null,
    loadMs: 0,
    runMs: 2,
    ...(preview === undefined ? {} : { preview }),
  }) as RunOutcome;

describe("TestResult", () => {
  it("shows the first rows of an SQL query under the visible test result", () => {
    const html = renderToStaticMarkup(
      <TestResult
        status={{
          kind: "done",
          outcome: result({
            columns: ["name", "loans"],
            rows: [
              ["ana", "3"],
              ["cy", null],
            ],
            truncated: true,
            error: null,
          }),
        }}
        suite="visible"
      />,
    );
    expect(html).toContain("1 of 2 visible tests passed.");
    expect(html).toContain('aria-label="Query result"');
    expect(html).toContain("<th>name</th><th>loans</th>");
    expect(html).toContain("<td>ana</td><td>3</td>");
    expect(html).toContain("<td>cy</td><td>NULL</td>");
    expect(html).toContain("Only the first 20 rows are shown.");
  });

  it("shows why a query did not run", () => {
    const html = renderToStaticMarkup(
      <TestResult
        status={{
          kind: "done",
          outcome: result({ columns: [], rows: [], truncated: false, error: "Binder Error: nme" }),
        }}
        suite="visible"
      />,
    );
    expect(html).toContain("Your query didn&#x27;t run:");
    expect(html).toContain("Binder Error: nme");
  });

  it("shows no rows for a Python problem", () => {
    const html = renderToStaticMarkup(
      <TestResult status={{ kind: "done", outcome: result() }} suite="visible" />,
    );
    expect(html).not.toContain("Query result");
  });
});
