// The questions of a session, as slices of its log, as the server cuts them (docs/session.md,
// "Questions"). The first question starts with the session and each later one at a
// question_started event. A test run goes with the question of the code it ran on.

import type { LogEvent, Question } from "../api/schemas";

/** The events of question `index`, without the question_started event that opens it. */
export function questionEvents(events: readonly LogEvent[], index: number): LogEvent[] {
  const owner = new Map<number, number>();
  const out: LogEvent[] = [];
  let current = 0;
  for (const e of events) {
    const ev = e.event;
    if (ev.kind === "question_started") {
      current = ev.index;
      continue;
    }
    if (ev.kind === "code_snapshot") owner.set(e.seq, current);
    const belongs = ev.kind === "test_run" ? (owner.get(ev.code_seq) ?? current) : current;
    if (belongs === index) out.push(e);
  }
  return out;
}

/** "Question 2 of 3: Title", or null for a session of one question. */
export function questionLabel(questions: readonly Question[], index: number): string | null {
  if (questions.length < 2) return null;
  const title = questions[index]?.title;
  const of = `Question ${String(index + 1)} of ${String(questions.length)}`;
  return title === undefined ? of : `${of}: ${title}`;
}
