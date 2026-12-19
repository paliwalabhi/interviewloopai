import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { MessageList } from "../chat/ChatPanel";
import { stageViews, timerView } from "./clock";
import { OverrunWarning } from "./OverrunWarning";
import { StageBar } from "./StageBar";
import { Timer } from "./Timer";
import { sessionIdFrom, withSessionId } from "./url";
import { designProblem, makeState } from "../test/fixtures";

describe("StageBar", () => {
  it("lists every stage in order and marks the current one", () => {
    const state = makeState({ stage: "estimation" });
    const html = renderToStaticMarkup(
      <StageBar
        stages={stageViews(designProblem, state, new Set(["requirements", "estimation"]))}
      />,
    );
    expect(html.indexOf("Requirements")).toBeLessThan(html.indexOf("Estimation"));
    expect(html).toMatch(
      /<li class="stage stage-current" aria-current="step"><span class="stage-name">Estimation/,
    );
    expect(html).toContain("7 min, done");
    expect(html).toContain("12 min, to come");
  });
});

describe("Timer", () => {
  it("shows the time left in the stage and the interview", () => {
    const html = renderToStaticMarkup(
      <Timer view={timerView(makeState(), 60_000)} ended={false} />,
    );
    expect(html).toContain("06:00 left in this stage");
    expect(html).toContain("25:00 left in the interview");
  });

  it("shows how far past the deadline the stage is", () => {
    const html = renderToStaticMarkup(
      <Timer view={timerView(makeState(), 425_000)} ended={false} />,
    );
    expect(html).toContain("Over by 00:05");
    expect(html).toContain("timer-over");
  });

  it("says the interview is over after the end", () => {
    const view = timerView(
      makeState({ ended: true, stage_ends_ms: null, session_ends_ms: null }),
      0,
    );
    expect(renderToStaticMarkup(<Timer view={view} ended />)).toContain("The interview is over.");
  });
});

describe("OverrunWarning", () => {
  it("is an alert with the message", () => {
    expect(renderToStaticMarkup(<OverrunWarning message="Time is up." />)).toBe(
      '<p class="overrun" role="alert">Time is up.</p>',
    );
  });

  it("shows nothing without a message", () => {
    expect(renderToStaticMarkup(<OverrunWarning message={null} />)).toBe("");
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
