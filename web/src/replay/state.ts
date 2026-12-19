// The replay of a session: the state at any event, rebuilt from the log up to that event. The
// index is built once, so jumping to any point is a lookup, not a walk over the log.

import type { EventBody, LogEvent } from "../api/schemas";

export interface ReplayState {
  seq: number;
  stage: string | null;
  /** The latest code snapshot at or before this event. */
  code: { seq: number; code: string } | null;
  testRuns: LogEvent[];
  hints: LogEvent[];
  /** The latest drawing at or before this event. */
  diagram: { seq: number; scene: Record<string, unknown> } | null;
  ended: boolean;
}

interface Point {
  stage: string | null;
  code: number; // index into the log, or -1
  diagram: number;
  runs: number; // how many test runs so far
  hints: number;
  ended: boolean;
}

export interface Replay {
  events: readonly LogEvent[];
  has: (seq: number) => boolean;
  /** The state at the event with this seq, or null when the log has no such event. */
  at: (seq: number) => ReplayState | null;
}

export function buildReplay(events: readonly LogEvent[]): Replay {
  const index = new Map<number, number>();
  const points: Point[] = [];
  const runs: LogEvent[] = [];
  const hints: LogEvent[] = [];
  let p: Point = { stage: null, code: -1, diagram: -1, runs: 0, hints: 0, ended: false };
  events.forEach((e, i) => {
    const ev = e.event;
    p = { ...p };
    if (ev.kind === "phase_entered") p.stage = ev.phase;
    else if (ev.kind === "code_snapshot") p.code = i;
    else if (ev.kind === "diagram") p.diagram = i;
    else if (ev.kind === "test_run") p.runs = runs.push(e);
    else if (ev.kind === "hint") p.hints = hints.push(e);
    else if (ev.kind === "session_ended") p.ended = true;
    points.push(p);
    index.set(e.seq, i);
  });

  const at = (seq: number): ReplayState | null => {
    const i = index.get(seq);
    if (i === undefined) return null;
    const point = points[i];
    if (!point) return null;
    const code = events[point.code];
    const diagram = events[point.diagram];
    return {
      seq,
      stage: point.stage,
      code: code?.event.kind === "code_snapshot" ? { seq: code.seq, code: code.event.code } : null,
      testRuns: runs.slice(0, point.runs),
      hints: hints.slice(0, point.hints),
      diagram:
        diagram?.event.kind === "diagram" ? { seq: diagram.seq, scene: diagram.event.scene } : null,
      ended: point.ended,
    };
  };
  return { events, has: (seq) => index.has(seq), at };
}

/** One line for an event in the timeline. */
export function describeEvent(ev: EventBody, stageNames: ReadonlyMap<string, string>): string {
  switch (ev.kind) {
    case "phase_entered":
      return `Stage: ${stageNames.get(ev.phase) ?? ev.phase}`;
    case "turn":
      return `${ev.speaker === "candidate" ? "You" : "Interviewer"}: ${ev.text}`;
    case "code_snapshot":
      return "Code saved";
    case "test_run": {
      const suite = ev.suite === "visible" ? "Visible tests" : "Hidden tests";
      return `${suite}: ${String(ev.passed)} passed, ${String(ev.failed)} failed`;
    }
    case "hint":
      return `Hint ${String(ev.level)}: ${ev.text}`;
    case "probe":
      return `Interviewer: ${ev.text}`;
    case "diagram":
      return "Drawing saved";
    case "stated_number":
      return `Number stated: ${ev.label}, ${String(ev.value)} ${ev.unit}`;
    case "integrity_signal":
      return ev.signal === "paste"
        ? `Pasted ${String(ev.chars ?? 0)} characters`
        : `Left the page for ${String(Math.round((ev.duration_ms ?? 0) / 1000))} s`;
    case "session_ended":
      return "The interview ended";
  }
}

/** The event the address names: a seq, null when there is none, or "invalid". */
export function seqFrom(search: string): number | null | "invalid" {
  const raw = new URLSearchParams(search).get("seq");
  if (raw === null) return null;
  return /^\d{1,9}$/.test(raw) ? Number(raw) : "invalid";
}
