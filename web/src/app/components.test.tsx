import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { MessageList } from "../chat/ChatPanel";
import { timerView } from "./clock";
import { Timer } from "./Timer";
import { sessionIdFrom, withSessionId } from "./url";
import { designProblem, makeState } from "../test/fixtures";

describe("Timer", () => {
  const MIN = 60_000;
  const state = makeState({ session_ends_ms: 45 * MIN });
  const at = (now: number): string =>
    renderToStaticMarkup(<Timer view={timerView(state, now)} ended={false} />);
  const banner = "The interview ends in 5 minutes or less.";

  it("is one clock, plain with 6:00 left", () => {
    const html = at(39 * MIN);
    expect(html).toContain("06:00 left");
    expect(html).not.toContain("stage");
    expect(html).not.toContain("timer-ending");
    expect(html).not.toContain(banner);
    expect(html).toContain('role="status"');
  });

  it.each([
    [40 * MIN, "05:00"],
    [45 * MIN, "00:00"],
  ])("turns red and puts up a banner at %i ms", (now, clock) => {
    const html = at(now);
    expect(html).toContain(`${clock} left`);
    expect(html).toContain("timer-ending");
    expect(html).toMatch(new RegExp(`role="status"[^>]*>${banner}<`));
    expect(html).not.toContain('role="alert"');
  });

  it("says the interview is over after the end, with no banner", () => {
    const over = makeState({ ended: true, stage_ends_ms: null, session_ends_ms: null });
    const html = renderToStaticMarkup(<Timer view={timerView(over, 0)} ended />);
    expect(html).toContain("The interview is over.");
    expect(html).not.toContain(banner);
  });
});
