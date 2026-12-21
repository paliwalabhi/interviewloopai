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

describe("MessageList", () => {
  it("labels each speaker and the hint level", () => {
    const html = renderToStaticMarkup(
      <MessageList
        messages={[
          { key: "1", role: "candidate", text: "Hi" },
          { key: "2", role: "hint", level: 2, text: "Use a queue." },
        ]}
      />,
    );
    expect(html).toContain('data-role="candidate"');
    expect(html).toContain("You");
    expect(html).toContain("Hint 2");
  });

  it("escapes what the candidate typed", () => {
    const html = renderToStaticMarkup(
      <MessageList messages={[{ key: "1", role: "candidate", text: "<script>x</script>" }]} />,
    );
    expect(html).not.toContain("<script>");
  });
});

describe("session id in the address", () => {
  it("reads a well-formed id and ignores anything else", () => {
    expect(sessionIdFrom("?session=abc123")).toBe("abc123");
    expect(sessionIdFrom("?session=../x")).toBeNull();
    expect(sessionIdFrom("")).toBeNull();
  });

  it("writes the id into the address", () => {
    expect(withSessionId("http://127.0.0.1:4173/?x=1#top", "s1")).toBe(
      "http://127.0.0.1:4173/?session=s1",
    );
  });
});
