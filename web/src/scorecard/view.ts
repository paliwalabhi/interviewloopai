// Small pure pieces of the scorecard page, kept apart so they can be tested on their own.

import type { Evaluation, Scorecard } from "../api/schemas";

/** How often the page reads the evaluation status while it runs. */
export const POLL_MS = 2000;

/** The link from a quote to its event. The session page opens on `?seq=N` (Q14 marks it). */
export function quoteHref(sessionId: string, seq: number): string {
  return `?${new URLSearchParams({ session: sessionId, seq: String(seq) }).toString()}`;
}

/** Whether to offer an evaluation, wait for the running one, or read the scorecard. */
export function pollStep(evaluation: Evaluation): "offer" | "wait" | "show" {
  if (evaluation.status === "not_started") return "offer";
  return evaluation.status === "running" ? "wait" : "show";
}

export function levelText(level: number | null): string {
  return level === null ? "Not assessed" : `Level ${String(level)} of 4`;
}

/** Every quote on a scorecard, in the dimensions and the unscored strengths of every question. */
export function quoteCount(card: Scorecard): number {
  if (card.status === "failed") return 0;
  let n = 0;
  for (const part of [card, ...card.questions]) {
    for (const d of part.dimensions) for (const s of d.signals) n += s.evidence.length;
    for (const s of part.unscored_strengths) n += s.evidence.length;
  }
  return n;
}

/** One choice of what a dispute is about: a dimension, and its question when there are several. */
export interface DisputeTarget {
  value: string;
  label: string;
  dimensionId: string;
  question: number | null;
}

/** The dimensions a dispute can name. With several questions each is named with its question. */
export function disputeTargets(card: Scorecard): DisputeTarget[] {
  if (card.status === "failed") return [];
  if (card.questions.length === 0)
    return card.dimensions.map((d) => ({
      value: d.id,
      label: d.name,
      dimensionId: d.id,
      question: null,
    }));
  return card.questions.flatMap((q) =>
    q.dimensions.map((d) => ({
      value: `${String(q.index)}:${d.id}`,
      label: `Question ${String(q.index + 1)}: ${d.name}`,
      dimensionId: d.id,
      question: q.index,
    })),
  );
}

export function plural(n: number, one: string, many: string): string {
  return `${String(n)} ${n === 1 ? one : many}`;
}

const openKey = (sessionId: string): string => `scorecard-open:${sessionId}`;

/** The areas left open in this tab. None when there is no storage, or what it holds is not a list. */
export function readOpen(sessionId: string): ReadonlySet<string> {
  try {
    const saved: unknown = JSON.parse(sessionStorage.getItem(openKey(sessionId)) ?? "[]");
    return new Set(Array.isArray(saved) ? saved.filter((id) => typeof id === "string") : []);
  } catch {
    return new Set();
  }
}

export function saveOpen(sessionId: string, open: ReadonlySet<string>): void {
  try {
    sessionStorage.setItem(openKey(sessionId), JSON.stringify([...open]));
  } catch {
    // Storage can be off or full. The areas then start closed next time.
  }
}
