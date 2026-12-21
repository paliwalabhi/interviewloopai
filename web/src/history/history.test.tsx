import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { SessionSummary } from "../api/schemas";
import { historyFrom } from "../app/url";
import { HistoryList } from "./HistoryList";

function summary(over: Partial<SessionSummary> = {}): SessionSummary {
  return {
    session_id: "s1",
    problem_id: "shared-case",
    problem_title: "Support agents sharing one customer case",
    started_at: "2026-12-21T10:00:00Z",
    mode: "text",
    ended: true,
    evaluation: "evaluated",
    replay_seq: 2,
    ...over,
  };
}

describe("historyFrom", () => {
  it("opens the history at ?view=history and nowhere else", () => {
    expect(historyFrom("?view=history")).toBe(true);
    expect(historyFrom("?session=s1")).toBe(false);
    expect(historyFrom("")).toBe(false);
  });
});

describe("HistoryList", () => {
  it("lists each interview with links to open it, replay it and read its scorecard", () => {
    const html = renderToStaticMarkup(
      <HistoryList
        sessions={[
          summary(),
          summary({
            session_id: "s2",
            mode: "voice",
            ended: false,
            evaluation: null,
            replay_seq: null,
          }),
        ]}
      />,
    );
    expect(html).toContain("Support agents sharing one customer case");
    expect(html).toContain('href="?session=s1"');
    expect(html).toContain('href="?session=s1&amp;seq=2"');
    expect(html).toContain('href="?session=s1#scorecard"');
    expect(html).toContain("Scored");
    expect(html).toContain("Spoken");
    expect(html).toContain("In progress");
    // An interview still running has no scorecard, and one with nothing to replay has no replay.
    expect(html).not.toContain('href="?session=s2#scorecard"');
    expect(html).not.toContain('href="?session=s2&amp;seq=');
  });

  it("names each evaluation state in words", () => {
    const states = [
      ["running", "Scoring"],
      ["failed", "Scoring failed"],
      ["not_started", "Not scored yet"],
    ] as const;
    for (const [evaluation, words] of states) {
      expect(renderToStaticMarkup(<HistoryList sessions={[summary({ evaluation })]} />)).toContain(
        words,
      );
    }
  });

  it("says when there is nothing yet", () => {
    expect(renderToStaticMarkup(<HistoryList sessions={[]} />)).toContain("No interviews yet.");
  });
});
