// Shared test data that follows docs/api.md.

import type { LogEvent, Problem, SessionState } from "../api/schemas";

export const designProblem: Problem = {
  id: "shared-case",
  title: "Support agents sharing one customer case",
  interview_type: "design",
  statement: "Design the system.",
  stages: [
    { id: "requirements", name: "Requirements", minutes: 7 },
    { id: "estimation", name: "Estimation", minutes: 7 },
    { id: "architecture", name: "Architecture", minutes: 12 },
  ],
  starter_code: null,
  hidden_tests_stage: null,
};

export const codingProblem: Problem = {
  id: "token-budget",
  title: "Fit messages into a token budget",
  interview_type: "coding",
  statement: "Write fit_messages.",
  stages: [
    { id: "clarify", name: "Clarify", minutes: 5 },
    { id: "test", name: "Test and extend", minutes: 8 },
    { id: "wrap_up", name: "Complexity and wrap-up", minutes: 5 },
  ],
  starter_code: "def fit_messages(messages, budget, count_tokens):\n    ...\n",
  hidden_tests_stage: "test",
};

export function makeState(over: Partial<SessionState> = {}): SessionState {
  return {
    stage: "requirements",
    stage_ends_ms: 420_000,
    session_ends_ms: 1_560_000,
    elapsed_ms: 0,
    overrun_warning: false,
    hints_given: 0,
    hint_offer_open: false,
    hidden_tests_released: false,
    ended: false,
    deadline_mode: "auto",
    grace_seconds: 60,
    ...over,
  };
}

export function turn(seq: number, speaker: "candidate" | "interviewer", text: string): LogEvent {
  return { seq, event: { kind: "turn", at_ms: seq * 1000, speaker, text } };
}

export function phase(seq: number, id: string): LogEvent {
  return {
    seq,
    event: { kind: "phase_entered", at_ms: seq * 1000, phase: id, reason: "candidate" },
  };
}

/** A JSON response, as the server sends it. */
export function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** A text/event-stream response whose body arrives in the given chunks. */
export function streamResponse(chunks: readonly string[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const c of chunks) controller.enqueue(encoder.encode(c));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

export function sse(frame: { type: string }): string {
  return `event: ${frame.type}\ndata: ${JSON.stringify(frame)}\n\n`;
}
