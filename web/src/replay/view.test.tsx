import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { LogEvent } from "../api/schemas";
import { designProblem } from "../test/fixtures";
import { ReplayView } from "./ReplayView";

const events: LogEvent[] = [
  { seq: 1, event: { kind: "phase_entered", at_ms: 0, phase: "requirements", reason: "start" } },
  { seq: 2, event: { kind: "turn", at_ms: 1, speaker: "candidate", text: "What peak load?" } },
  { seq: 3, event: { kind: "session_ended", at_ms: 2, reason: "candidate" } },
];

describe("ReplayView", () => {
  it("lists every event and marks the one the address names", () => {
    const html = renderToStaticMarkup(
      <ReplayView sessionId="s1" problem={designProblem} events={events} seq={2} />,
    );
    expect(html).toContain("Stage: Requirements");
    expect(html).toContain("The interview ended");
    expect(html).toMatch(/id="event-2"[^>]*aria-current="true"/);
    expect(html).not.toMatch(/id="event-1"[^>]*aria-current/);
    expect(html).toContain('href="?session=s1&amp;seq=3"');
  });

  it("shows a message, not an error page, for an event that is not in the log", () => {
    const html = renderToStaticMarkup(
      <ReplayView sessionId="s1" problem={designProblem} events={events} seq={99} />,
    );
    expect(html).toContain("There is no event 99 in this interview.");
    expect(html).toContain("What peak load?");
  });

  it("shows a message for a seq that is not a number", () => {
    const html = renderToStaticMarkup(
      <ReplayView sessionId="s1" problem={designProblem} events={events} seq="invalid" />,
    );
    expect(html).toContain("That link does not name an event.");
  });
});
