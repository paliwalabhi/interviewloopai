// Shared test data that follows docs/api.md.

import type { HiddenTests, LogEvent, Problem, QuestionScore, SessionState } from "../api/schemas";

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
  packages: [],
  data_sql: null,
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
  packages: [],
  data_sql: null,
};

export function makeState(over: Partial<SessionState> = {}): SessionState {
  return {
    stage: "requirements",
    stage_ends_ms: 420_000,
    session_ends_ms: 1_560_000,
    elapsed_ms: 0,
    hints_given: 0,
    hint_offer_open: false,
    hidden_tests_released: false,
    ended: false,
    question_index: 0,
    question_count: 1,
    question_ends_ms: 1_560_000,
    ...over,
  };
}

export function turn(seq: number, speaker: "candidate" | "interviewer", text: string): LogEvent {
  return {
    seq,
    event: { kind: "turn", at_ms: seq * 1000, speaker, text, source: "typed", corrects: null },
  };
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

export const scorecard = {
  status: "evaluated" as const,
  evaluation_id: 4,
  created_at_ms: 1_800_000_000_000,
  models: ["gemini:gemini-3-flash"],
  rubric_id: "shared-case",
  rubric_version: "2",
  label: "Scores are not yet validated against human interviewers.",
  overall: { level: 1, areas_reached: 1, areas: 2 },
  dimensions: [
    {
      id: "requirements",
      name: "Requirements",
      level: 3,
      confidence: "high" as const,
      run_levels: [3, 3, 3],
      why_not_higher: [{ id: "req_slo", question: "Did they set a latency target?" }],
      caps_applied: [],
      signals: [
        {
          id: "req_scale",
          question: "Did they ask about scale?",
          answer: "present" as const,
          evidence: [{ seq: 12, quote: "What peak load should I plan for?", corrected: false }],
          reason: "",
        },
        {
          id: "req_slo",
          question: "Did they set a latency target?",
          answer: "absent" as const,
          evidence: [],
          reason: "No target was named.",
        },
      ],
    },
    {
      id: "estimation",
      name: "Estimation",
      level: null,
      confidence: "low" as const,
      run_levels: [null, null, null],
      why_not_higher: [],
      caps_applied: ["The session ended before this stage."],
      signals: [],
    },
  ],
  unscored_strengths: [
    {
      text: "Named the trade-off clearly.",
      evidence: [{ seq: 20, quote: "locking costs", corrected: false }],
    },
  ],
  integrity: { paste_count: 1, focus_loss_count: 2 },
  hidden_tests: null as HiddenTests | null,
  wording_from_version: null,
  redirects: [] as { seq: number; text: string }[],
  questions: [] as QuestionScore[],
};

export const failedScorecard = {
  status: "failed" as const,
  evaluation_id: 5,
  created_at_ms: 1_800_000_000_000,
  label: "Scores are not yet validated against human interviewers.",
  reasons: ["The model's answer did not match the rubric."],
};
