// The replay: the timeline of what happened, with one marked, and the state at that event.

import { type MouseEvent, type ReactNode, useMemo } from "react";

import type { LogEvent } from "../api/schemas";
import { quoteHref } from "../scorecard/view";
import { buildReplay, describeEvent, type ReplayState, timeline } from "./state";

export interface ReplayViewProps {
  sessionId: string;
  events: readonly LogEvent[];
  /** The event to mark, or "invalid" when the address names none. */
  seq: number | "invalid";
  /** Called instead of following a link to another event, so the page need not reload. */
  onPick?: (seq: number, e: MouseEvent<HTMLAnchorElement>) => void;
  /** Draws the board at a drawing. Without it the page names the drawing. */
  renderBoard?: (scene: Record<string, unknown>, seq: number) => ReactNode;
}

function State({
  state,
  renderBoard,
}: {
  state: ReplayState;
  renderBoard: ReplayViewProps["renderBoard"];
}) {
  return (
    <div className="replay-state" data-testid="replay-state" data-seq={state.seq}>
      {state.ended && <p>The interview had ended.</p>}
      {state.code && (
        <section aria-label="Code at this point">
          <h3>Code, saved at event {state.code.seq}</h3>
          <pre className="replay-code" data-testid="replay-code">
            {state.code.code}
          </pre>
        </section>
      )}
      {state.testRuns.length > 0 && (
        <section aria-label="Test runs so far">
          <h3>Test runs so far</h3>
          <ul>
            {state.testRuns.map((r) =>
              r.event.kind === "test_run" ? (
                <li key={r.seq}>
                  {r.event.suite === "visible" ? "Visible" : "Hidden"} tests on the code of event{" "}
                  {r.event.code_seq}: {r.event.passed} passed, {r.event.failed} failed
                </li>
              ) : null,
            )}
          </ul>
        </section>
      )}
      {state.hints.length > 0 && (
        <section aria-label="Hints so far">
          <h3>Hints so far</h3>
          <ul>
            {state.hints.map((h) =>
              h.event.kind === "hint" ? (
                <li key={h.seq}>
                  Hint {h.event.level}: {h.event.text}
                </li>
              ) : null,
            )}
          </ul>
        </section>
      )}
      {state.diagram && (
        <section aria-label="Drawing at this point">
          <h3>Drawing, saved at event {state.diagram.seq}</h3>
          {renderBoard ? renderBoard(state.diagram.scene, state.diagram.seq) : null}
        </section>
      )}
    </div>
  );
}

export function ReplayView({ sessionId, events, seq, onPick, renderBoard }: ReplayViewProps) {
  const replay = useMemo(() => buildReplay(events), [events]);
  const state = seq === "invalid" ? null : replay.at(seq);

  return (
    <div className="replay">
      <ol className="timeline" aria-label="Timeline">
        {timeline(events).map((e) => {
          const marked = e.seq === seq;
          return (
            <li
              key={e.seq}
              id={`event-${String(e.seq)}`}
              className={marked ? "timeline-event marked" : "timeline-event"}
              aria-current={marked ? "true" : undefined}
              data-seq={e.seq}
            >
              <a
                href={quoteHref(sessionId, e.seq)}
                onClick={(click) => {
                  onPick?.(e.seq, click);
                }}
              >
                <span className="event-seq">{e.seq}</span> {describeEvent(e.event)}
              </a>
            </li>
          );
        })}
      </ol>
      <div className="replay-side">
        {seq === "invalid" && <p role="status">That link does not name an event.</p>}
        {seq !== "invalid" && state === null && (
          <p role="status">There is no event {seq} in this interview.</p>
        )}
        {state && <State state={state} renderBoard={renderBoard} />}
      </div>
    </div>
  );
}
