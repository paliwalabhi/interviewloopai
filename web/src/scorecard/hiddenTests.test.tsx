import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { decode } from "../api/decode";
import { scorecardDecoder, type HiddenTests } from "../api/schemas";
import { scorecard } from "../test/fixtures";
import { ScorecardView } from "./ScorecardView";

function shown(hidden: HiddenTests | null): string {
  const card = decode(scorecardDecoder, { ...scorecard, hidden_tests: hidden });
  return renderToStaticMarkup(<ScorecardView sessionId="s1" card={card} />);
}

describe("what a scorecard says about the hidden tests", () => {
  it.each<[HiddenTests, string]>([
    [{ status: "ran", passed: 12, failed: 4 }, "Hidden tests: 12 passed, 4 failed."],
    [
      { status: "load_error" },
      "Your final code did not load, so every hidden test counts as failed.",
    ],
    [
      { status: "timeout" },
      "The hidden tests did not finish in time, so every one counts as failed.",
    ],
    [{ status: "not_run" }, "The hidden tests did not run, so no test cap was applied."],
  ])("says it for %o", (hidden, sentence) => {
    expect(shown(hidden)).toContain(sentence);
  });

  it.each<[string, HiddenTests | null]>([
    ["a round that does not use them", { status: "not_used" }],
    ["a server that does not say", null],
  ])("says nothing for %s", (_, hidden) => {
    expect(shown(hidden).toLowerCase()).not.toContain("hidden test");
  });
});
