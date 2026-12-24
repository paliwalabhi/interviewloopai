import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { failedScorecard, scorecard } from "../test/fixtures";
import { ScorecardView } from "./ScorecardView";
import { levelText, pollStep, quoteHref, quoteCount } from "./view";

describe("quoteHref", () => {
  it("points at the session with ?seq=N, so the quote opens on its event", () => {
    expect(quoteHref("s1", 12)).toBe("?session=s1&seq=12");
  });
});

describe("pollStep", () => {
  it("offers to evaluate, waits while one runs and shows it once it has finished", () => {
    const at = (status: "not_started" | "running" | "evaluated" | "failed") => ({
      status,
      evaluation_id: 1,
      models: [],
      created_at_ms: null,
      attempts: 1,
    });
    expect(pollStep(at("not_started"))).toBe("offer");
    expect(pollStep(at("running"))).toBe("wait");
    expect(pollStep(at("evaluated"))).toBe("show");
    expect(pollStep(at("failed"))).toBe("show");
  });
});

describe("levelText", () => {
  it("names a level out of 4, or says it was not assessed", () => {
    expect(levelText(3)).toBe("Level 3 of 4");
    expect(levelText(null)).toBe("Not assessed");
  });
});

describe("quoteCount", () => {
  it("counts every quote on the scorecard", () => {
    expect(quoteCount(scorecard)).toBe(2);
  });
});

describe("ScorecardView", () => {
  it("shows each dimension's level, why not higher, caps and quotes that link to their events", () => {
    const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={scorecard} />);
    expect(html).toContain("Scores are not yet validated against human interviewers.");
    expect(html).toContain("Requirements");
    expect(html).toContain("Level 3 of 4");
    expect(html).toContain("Did they set a latency target?");
    expect(html).toContain("Not assessed");
    expect(html).toContain("The session ended before this stage.");
    expect(html).toContain('href="?session=s1&amp;seq=12"');
    expect(html).toContain("What peak load should I plan for?");
    expect(html).toContain("Named the trade-off clearly.");
    expect(html).toContain("1 paste");
    expect(html).toContain("2 focus losses");
  });

  it("shows each level as a meter too, with its own look when not assessed", () => {
    const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={scorecard} />);
    expect(html).toContain('data-level="3"');
    expect(html).toContain('data-level="none"');
    expect(html.match(/class="meter"/g)).toHaveLength(3);
  });

  it("starts with every area closed, so the levels read as a summary", () => {
    const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={scorecard} />);
    expect(html.match(/<details/g)).toHaveLength(2);
    expect(html).not.toContain("open=");
    expect(html).toContain("Open all");
  });

  it("shows the overall level first, with how many areas were reached", () => {
    const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={scorecard} />);
    expect(html).toContain("Overall: <span");
    expect(html).toContain("Level 1 of 4");
    expect(html).toContain("1 of 2 areas reached");
    expect(html.indexOf("Overall")).toBeLessThan(html.indexOf("Requirements"));
  });

  it("marks a quote from words the candidate corrected, and lists the redirects", () => {
    const card = structuredClone(scorecard);
    const quote = card.dimensions[0]?.signals[0]?.evidence[0];
    if (quote) quote.corrected = true;
    card.redirects = [{ seq: 30, text: "The statement says refunds move real money. How?" }];
    const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={card} />);
    expect(html).toContain('data-corrected="true"');
    expect(html).toContain("corrected during the interview");
    expect(html).toContain("Redirects");
    expect(html).toContain("The statement says refunds move real money. How?");
    expect(html).toContain('href="?session=s1&amp;seq=30"');
    expect(quoteCount(card)).toBe(2);
  });

  it("shows no mark and no redirect list when there are none", () => {
    const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={scorecard} />);
    expect(html).not.toContain('data-corrected="true"');
    expect(html).not.toContain("Redirects");
  });

  it("shows a failed evaluation as failed, with its reasons and no level", () => {
    const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={failedScorecard} />);
    expect(html).toContain("Scores are not yet validated against human interviewers.");
    expect(html).toContain("The scoring failed");
    expect(html).toContain("The model&#x27;s answer did not match the rubric.");
    expect(html).not.toContain("Level ");
  });

  it("marks a level the three runs disagreed on, and not a dimension that was not assessed", () => {
    const [first, second] = scorecard.dimensions;
    if (!first || !second) throw new Error("fixture");
    const disagreed = { ...first, level: 2, confidence: "low" as const, run_levels: [2, 3, 2] };
    const card = { ...scorecard, dimensions: [disagreed, second] };
    const html = renderToStaticMarkup(<ScorecardView sessionId="s1" card={card} />);
    expect(html.match(/Low confidence/g)).toHaveLength(1);
  });
});
