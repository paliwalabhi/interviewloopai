import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { decode } from "../api/decode";
import { scorecardDecoder } from "../api/schemas";
import { scorecard } from "../test/fixtures";
import { ScorecardView } from "./ScorecardView";

const SENTENCE =
  "This attempt was scored with rubric version 2, whose wording was not saved. " +
  "The wording here is from version 3.";

function shown(extra: object): string {
  const card = decode(scorecardDecoder, { ...scorecard, ...extra });
  return renderToStaticMarkup(<ScorecardView sessionId="s1" card={card} />);
}

describe("whose wording a scorecard shows", () => {
  it("says so when it is another version's", () => {
    expect(shown({ wording_from_version: "3" })).toContain(SENTENCE);
  });

  it("says so for one question of several", () => {
    const question = {
      index: 0,
      problem_id: "shared-case",
      title: "Shared case",
      reached: true,
      rubric_id: "shared-case",
      rubric_version: "2",
      overall: scorecard.overall,
      dimensions: scorecard.dimensions,
      unscored_strengths: [],
      wording_from_version: "3",
    };
    expect(shown({ dimensions: [], questions: [question] })).toContain(SENTENCE);
  });

  it.each([[{ wording_from_version: null }], [{}]])("says nothing for %o", (extra) => {
    expect(shown(extra)).not.toContain("wording");
  });
});
