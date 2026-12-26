import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { QuestionScore } from "../api/schemas";
import { scorecard } from "../test/fixtures";
import { ScorecardView } from "./ScorecardView";
import { disputeTargets, quoteCount } from "./view";

const reached: QuestionScore = {
  index: 0,
  problem_id: "shared-case",
  title: "Support agents sharing one customer case",
  reached: true,
  rubric_id: "shared-case",
  rubric_version: "2",
  overall: scorecard.overall,
  hidden_tests: { status: "timeout" },
  wording_from_version: null,
  dimensions: scorecard.dimensions,
  unscored_strengths: scorecard.unscored_strengths,
};
const notReached: QuestionScore = {
  index: 1,
  problem_id: "token-budget",
  title: "Fit messages into a token budget",
  reached: false,
  rubric_id: null,
  rubric_version: null,
  overall: { level: null, areas_reached: 0, areas: 0 },
  dimensions: [],
  unscored_strengths: [],
  hidden_tests: null,
  wording_from_version: null,
};
const card = {
  ...scorecard,
  rubric_id: "",
  rubric_version: "",
  dimensions: [],
  unscored_strengths: [],
  questions: [reached, notReached],
};

describe("a scorecard of several questions", () => {
  const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={card} />);

  it("shows each question under its number and title, with its own areas", () => {
    expect(html).toContain("Question 1: Support agents sharing one customer case");
    expect(html).toContain("Question 2: Fit messages into a token budget");
    expect(html).toContain('data-question="0"');
    expect(html).toContain("Requirements");
    expect(html).toContain('href="?session=s1&amp;seq=12"');
  });

  it("says a question the interview ended before was not reached", () => {
    expect(html).toContain("Not reached");
    expect(html).toContain("Each of the 2 questions counts the same.");
  });

  it("says what happened to a question's own hidden tests", () => {
    expect(html.match(/did not finish in time/g)).toHaveLength(1);
  });

  it("counts the quotes of every question", () => {
    expect(quoteCount(card)).toBe(2);
  });

  it("lets a dispute name a dimension with its question", () => {
    expect(disputeTargets(card)).toEqual([
      {
        value: "0:requirements",
        label: "Question 1: Requirements",
        dimensionId: "requirements",
        question: 0,
      },
      {
        value: "0:estimation",
        label: "Question 1: Estimation",
        dimensionId: "estimation",
        question: 0,
      },
    ]);
  });

  it("names a dimension alone in a session of one question", () => {
    expect(disputeTargets(scorecard).map((t) => [t.value, t.question])).toEqual([
      ["requirements", null],
      ["estimation", null],
    ]);
  });
});
