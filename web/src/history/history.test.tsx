import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { SessionSummary } from "../api/schemas";
import { historyFrom } from "../app/url";
import { groupAttempts } from "./attempts";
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
    retry_of: null,
    job_level: "senior",
    question_count: 1,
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
  it("says how many more questions an interview of several asked", () => {
    const html = (count: number): string =>
      renderToStaticMarkup(<HistoryList sessions={[summary({ question_count: count })]} />);
    expect(html(3)).toContain("Support agents sharing one customer case and 2 more questions");
    expect(html(2)).toContain("and 1 more question<");
    expect(html(1)).not.toContain("more question");
  });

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

  it("says which job level each interview was at", () => {
    const html = renderToStaticMarkup(
      <HistoryList sessions={[summary({ job_level: "mid" }), summary({ session_id: "s2" })]} />,
    );
    expect(html).toContain("Typed, Mid-level, Ended");
    expect(html).toContain("Typed, Senior, Ended");
  });

  it("says when there is nothing yet", () => {
    expect(renderToStaticMarkup(<HistoryList sessions={[]} />)).toContain("No interviews yet.");
  });
});

describe("attempts", () => {
  it("groups each retry with the attempts before it, oldest attempt first", () => {
    const first = summary({ session_id: "a1", started_at: "2026-12-20T10:00:00Z" });
    const other = summary({ session_id: "b1", started_at: "2026-12-20T11:00:00Z" });
    const second = summary({
      session_id: "a2",
      retry_of: "a1",
      started_at: "2026-12-21T10:00:00Z",
    });
    const third = summary({ session_id: "a3", retry_of: "a2", started_at: "2026-12-21T12:00:00Z" });
    // The page comes newest first.
    const groups = groupAttempts([third, second, other, first]);
    expect(groups.map((g) => g.map((s) => s.session_id))).toEqual([["a1", "a2", "a3"], ["b1"]]);
  });

  it("shows each attempt's scorecard with no claim about a trend", () => {
    const html = renderToStaticMarkup(
      <HistoryList
        sessions={[summary({ session_id: "a2", retry_of: "a1" }), summary({ session_id: "a1" })]}
      />,
    );
    expect(html).toContain("Attempt 1");
    expect(html).toContain("Attempt 2");
    expect(html).toContain('href="?session=a1#scorecard"');
    expect(html).toContain('href="?session=a2#scorecard"');
    expect(html).toMatch(/Try again/);
    for (const word of ["improved", "better", "worse", "progress"]) {
      expect(html.toLowerCase()).not.toContain(word);
    }
  });
});
