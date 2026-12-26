// Checked types for every model and stream frame in docs/api.md, and every event in
// docs/event-log.md. The browser uses these types only after a decoder has passed.

import {
  array,
  bool,
  type Decoded,
  DecodeError,
  type Decoder,
  int,
  jsonObject,
  literal,
  nullable,
  num,
  object,
  str,
  tagged,
  withDefault,
} from "./decode";

// -- events ----------------------------------------------------------------------------------

const eventBody = {
  turn: object({
    kind: literal("turn"),
    at_ms: int,
    speaker: literal("candidate", "interviewer"),
    text: str,
    source: withDefault(literal("typed", "speech"), "typed"),
    /** The seq of the candidate turn whose words this one replaces. */
    corrects: withDefault(nullable(int), null),
  }),
  code_snapshot: object({ kind: literal("code_snapshot"), at_ms: int, language: str, code: str }),
  test_run: object({
    kind: literal("test_run"),
    at_ms: int,
    suite: literal("visible", "hidden"),
    code_seq: int,
    passed: int,
    failed: int,
    failures: array(str),
    provenance: literal("browser", "imported"),
    /** Whether the tests ran. Runs saved before this field have none. */
    outcome: withDefault(literal("ran", "load_error", "timeout"), "ran"),
  }),
  diagram: object({ kind: literal("diagram"), at_ms: int, scene: jsonObject }),
  hint: object({ kind: literal("hint"), at_ms: int, level: int, text: str }),
  phase_entered: object({
    kind: literal("phase_entered"),
    at_ms: int,
    phase: str,
    reason: nullable(literal("start", "timer", "candidate", "interviewer")),
  }),
  session_ended: object({
    kind: literal("session_ended"),
    at_ms: int,
    reason: literal("timer", "candidate"),
  }),
  /** The next question of a session with several. The first question has none. */
  question_started: object({
    kind: literal("question_started"),
    at_ms: int,
    index: int,
    problem_id: str,
    reason: literal("timer", "candidate"),
  }),
  probe: object({ kind: literal("probe"), at_ms: int, topic: str, text: str }),
  stated_number: object({
    kind: literal("stated_number"),
    at_ms: int,
    label: str,
    value: num,
    unit: str,
  }),
  integrity_signal: object({
    kind: literal("integrity_signal"),
    at_ms: int,
    signal: literal("paste", "focus_loss"),
    chars: nullable(int),
    duration_ms: nullable(int),
  }),
};

export const eventBodyDecoder = tagged("kind", eventBody);
export type EventBody = Decoded<typeof eventBodyDecoder>;

export const eventDecoder = object({ seq: int, event: eventBodyDecoder });
export type LogEvent = Decoded<typeof eventDecoder>;

// -- models ----------------------------------------------------------------------------------

export const healthDecoder = object({ status: literal("ok") });

export const stageDecoder = object({ id: str, name: str, minutes: int });
export type Stage = Decoded<typeof stageDecoder>;

const interviewTypeDecoder = literal("coding", "design", "case", "behavioural", "sql");

export const problemDecoder = object({
  id: str,
  title: str,
  interview_type: interviewTypeDecoder,
  statement: str,
  stages: array(stageDecoder),
  /** The problem's starter.py with \n line ends, or null for a design problem. */
  starter_code: nullable(str),
  /** The stage after which the hidden tests open, or null when the problem has none. */
  hidden_tests_stage: nullable(str),
  /** Pyodide packages the code and the tests load, such as duckdb. Most problems have none. */
  packages: withDefault(array(str), []),
  /** The tables and rows an SQL problem's query runs on, as SQL. Null for other rounds. */
  data_sql: withDefault(nullable(str), null),
});
export type Problem = Decoded<typeof problemDecoder>;

export const stateDecoder = object({
  stage: nullable(str),
  stage_ends_ms: nullable(int),
  session_ends_ms: nullable(int),
  elapsed_ms: int,
  hints_given: int,
  hint_offer_open: bool,
  hidden_tests_released: bool,
  ended: bool,
  /** The open question, from 0. Stages, hints and hidden tests are that question's. */
  question_index: withDefault(int, 0),
  question_count: withDefault(int, 1),
  /** When the open question's time is over. The next question then starts. */
  question_ends_ms: withDefault(nullable(int), null),
});
export type SessionState = Decoded<typeof stateDecoder>;

/** The answer to a nudge: the hint offer it wrote, if any, and the state after it. */
export const nudgeDecoder = object({ offer: nullable(eventDecoder), state: stateDecoder });
export type Nudge = Decoded<typeof nudgeDecoder>;

export const problemListDecoder = object({ problems: array(problemDecoder) });

export const roundDecoder = object({ name: str, problem_id: str });
export type Round = Decoded<typeof roundDecoder>;

/** A role and its rounds, each naming the problem it uses. */
/** The job level a session practises for. It picks the rubric. */
export const jobLevelDecoder = literal("mid", "senior");
export type JobLevel = Decoded<typeof jobLevelDecoder>;

export const roleDecoder = object({
  id: str,
  title: str,
  levels: array(jobLevelDecoder),
  rounds: array(roundDecoder),
});
export type Role = Decoded<typeof roleDecoder>;

export const roleListDecoder = object({ roles: array(roleDecoder) });

/** One question of a session: the problem it asks. */
export const questionDecoder = object({
  index: int,
  problem_id: str,
  title: str,
  interview_type: interviewTypeDecoder,
});
export type Question = Decoded<typeof questionDecoder>;

export const sessionDecoder = object({
  session_id: str,
  /** The open question's problem, or the last question's after the end. */
  problem: problemDecoder,
  state: stateDecoder,
  mode: withDefault(literal("text", "voice"), "text"),
  job_level: withDefault(jobLevelDecoder, "senior"),
  /** Every question in order. One for most sessions. */
  questions: withDefault(array(questionDecoder), []),
});
export type Session = Decoded<typeof sessionDecoder>;

export const sessionSummaryDecoder = object({
  session_id: str,
  problem_id: str,
  problem_title: str,
  started_at: str,
  mode: literal("text", "voice"),
  ended: bool,
  evaluation: nullable(literal("not_started", "running", "evaluated", "failed")),
  replay_seq: nullable(int),
  retry_of: withDefault(nullable(str), null),
  job_level: withDefault(jobLevelDecoder, "senior"),
  /** How many questions the session asks. The problem above is the first one's. */
  question_count: withDefault(int, 1),
});
export type SessionSummary = Decoded<typeof sessionSummaryDecoder>;

export const sessionListDecoder = object({
  sessions: array(sessionSummaryDecoder),
  next_offset: nullable(int),
});
export type SessionList = Decoded<typeof sessionListDecoder>;

export const feedbackDecoder = object({ id: int, rating: int, text: str, created_at_ms: int });
export type Feedback = Decoded<typeof feedbackDecoder>;

export const eventListDecoder = object({ events: array(eventDecoder) });

export const testSuiteDecoder = object({
  suite: literal("visible", "hidden"),
  language: str,
  source: str,
});
export type TestSuite = Decoded<typeof testSuiteDecoder>;

// -- scoring -----------------------------------------------------------------------------------

export const evaluationDecoder = object({
  status: literal("not_started", "running", "evaluated", "failed"),
  evaluation_id: nullable(int),
  models: array(str),
  created_at_ms: nullable(int),
  attempts: int,
});
export type Evaluation = Decoded<typeof evaluationDecoder>;

/** A level is 1 to 4. */
const level: Decoder<number> = (value, path) => {
  const n = int(value, path);
  if (n < 1 || n > 4) throw new DecodeError(path, "a level from 1 to 4");
  return n;
};

const evidenceDecoder = object({
  seq: int,
  quote: str,
  /** The candidate corrected the words of that turn during the interview. */
  corrected: withDefault(bool, false),
});

const dimensionDecoder = object({
  id: str,
  name: str,
  level: nullable(level),
  confidence: literal("high", "low"),
  run_levels: array(nullable(level)),
  why_not_higher: array(object({ id: str, question: str })),
  caps_applied: array(str),
  signals: array(
    object({
      id: str,
      question: str,
      answer: literal("present", "absent", "not_assessed"),
      evidence: array(evidenceDecoder),
      reason: str,
    }),
  ),
});
export type DimensionScore = Decoded<typeof dimensionDecoder>;

const overallDecoder = object({ level: nullable(level), areas_reached: int, areas: int });
const strengthDecoder = object({ text: str, evidence: array(evidenceDecoder) });

const hiddenNotCounted = <S extends string>(status: S) => object({ status: literal(status) });

/** What the scoring saw of the hidden tests on the final code. */
const hiddenTestsDecoder = tagged("status", {
  ran: object({ status: literal("ran"), passed: int, failed: int }),
  load_error: hiddenNotCounted("load_error"),
  timeout: hiddenNotCounted("timeout"),
  not_run: hiddenNotCounted("not_run"),
  not_used: hiddenNotCounted("not_used"),
});
export type HiddenTests = Decoded<typeof hiddenTestsDecoder>;

/** One question of a session with several, scored with its own rubric. */
const questionScoreDecoder = object({
  index: int,
  problem_id: str,
  title: str,
  /** False for a question the interview ended before. It has no levels. */
  reached: bool,
  rubric_id: nullable(str),
  rubric_version: nullable(str),
  overall: overallDecoder,
  dimensions: array(dimensionDecoder),
  unscored_strengths: array(strengthDecoder),
  hidden_tests: withDefault(nullable(hiddenTestsDecoder), null),
  wording_from_version: withDefault(nullable(str), null),
});
export type QuestionScore = Decoded<typeof questionScoreDecoder>;

export const scorecardDecoder = tagged("status", {
  evaluated: object({
    status: literal("evaluated"),
    evaluation_id: int,
    created_at_ms: int,
    models: array(str),
    rubric_id: str,
    rubric_version: str,
    label: str,
    overall: overallDecoder,
    dimensions: array(dimensionDecoder),
    unscored_strengths: array(strengthDecoder),
    integrity: object({ paste_count: int, focus_loss_count: int }),
    redirects: withDefault(array(object({ seq: int, text: str })), []),
    /** With several questions, one score for each, and the dimensions above are empty. */
    questions: withDefault(array(questionScoreDecoder), []),
    hidden_tests: withDefault(nullable(hiddenTestsDecoder), null),
    /** The rubric version the wording is from, when it is not the one this was scored with. */
    wording_from_version: withDefault(nullable(str), null),
  }),
  failed: object({
    status: literal("failed"),
    evaluation_id: int,
    created_at_ms: int,
    label: str,
    reasons: array(str),
  }),
});
export type Scorecard = Decoded<typeof scorecardDecoder>;
export type EvaluatedScorecard = Extract<Scorecard, { status: "evaluated" }>;

export const disputeDecoder = object({
  id: int,
  evaluation_id: int,
  dimension_id: nullable(str),
  reason: str,
  created_at_ms: int,
});
export type Dispute = Decoded<typeof disputeDecoder>;

export const errorDetailDecoder = object({ code: str, message: str });
export type ErrorDetail = Decoded<typeof errorDetailDecoder>;

export const errorBodyDecoder = object({ error: errorDetailDecoder });

// -- reply stream frames ---------------------------------------------------------------------

export const frameDecoder = tagged("type", {
  accepted: object({ type: literal("accepted"), event: eventDecoder }),
  delta: object({ type: literal("delta"), text: str }),
  interviewer: object({ type: literal("interviewer"), event: eventDecoder }),
  hint_offered: object({ type: literal("hint_offered"), event: eventDecoder }),
  hint: object({ type: literal("hint"), event: eventDecoder }),
  withheld: object({ type: literal("withheld"), event: eventDecoder, reason: str }),
  error: object({ type: literal("error"), error: errorDetailDecoder }),
  done: object({ type: literal("done"), state: stateDecoder }),
});
export type Frame = Decoded<typeof frameDecoder>;
