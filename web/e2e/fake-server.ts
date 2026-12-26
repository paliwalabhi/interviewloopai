// A fake InterviewLoop server for the browser tests. It follows docs/api.md: the same routes,
// bodies, error codes and reply stream, with a scripted interviewer and no model.
//
// It exists because no Python server can run until the server side ships `interviewloop serve`
// (Q7b). After that the browser tests can point at the real server with E2E_API_URL.
//
// Test-only routes under /__fake let a test change the deadline mode or move a session's clock.

import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { join } from "node:path";

type ReplyMode = "checked" | "streamed";

interface Stage {
  id: string;
  name: string;
  minutes: number;
}

interface Problem {
  id: string;
  title: string;
  interview_type: "coding" | "design" | "sql";
  statement: string;
  stages: Stage[];
  starter_code: string | null;
  hidden_tests_stage: string | null;
  packages?: string[];
  data_sql?: string | null;
}

type EventBody = { kind: string; at_ms: number } & Record<string, unknown>;

interface LoggedEvent {
  seq: number;
  event: EventBody;
}

interface Session {
  id: string;
  problem: Problem;
  mode: "text" | "voice";
  jobLevel: "mid" | "senior";
  startedAt: number;
  /** Added to the real clock, so a test can jump to a deadline. */
  offsetMs: number;
  events: LoggedEvent[];
  stageIndex: number;
  stageStartMs: number;
  ended: boolean;
  hints: number;
  offerOpen: boolean;
  /** When the candidate last sent a turn or new code, for the quiet-time hint offer. */
  lastActivityMs: number;
  lastOfferMs: number | null;
  evaluations: StoredEvaluation[];
  /** `Date.now()` when the running evaluation started, or null when none runs. */
  scoringSince: number | null;
  disputes: number;
  /** Dispute reasons with their dimension, for the export. */
  disputeList: { dimension_id: string | null; reason: string; created_at_ms: number }[];
  retryOf: string | null;
  feedback: { id: number; rating: number; text: string; created_at_ms: number }[];
}

interface StoredEvaluation {
  id: number;
  createdAtMs: number;
  card: Record<string, unknown>;
}

// The coding problem's own starter code and tests, so the browser tests can run the
// reference and the wrong solutions against them.
const CONTENT = join(import.meta.dirname, "..", "..", "content", "problems", "token-budget");
const read = (name: string): string =>
  readFileSync(join(CONTENT, name), "utf8").replace(/\r\n/g, "\n");
const STARTER = read("starter.py");
const VISIBLE_TESTS = read("tests_visible.py");
const HIDDEN_TESTS = read("tests_hidden.py");

// The sample SQL problem's files, so the browser tests run a query on DuckDB in Pyodide.
const SQL_CONTENT = join(import.meta.dirname, "..", "..", "tests", "content_format", "sample_sql");
const readSql = (name: string): string =>
  readFileSync(join(SQL_CONTENT, name), "utf8").replace(/\r\n/g, "\n");

const PROBLEMS: Problem[] = [
  {
    id: "token-budget",
    title: "Fit messages into a token budget",
    interview_type: "coding",
    statement: "Write fit_messages(messages, budget, count_tokens).",
    stages: [
      { id: "clarify", name: "Clarify", minutes: 5 },
      { id: "approach", name: "Approach", minutes: 7 },
      { id: "code", name: "Code", minutes: 20 },
      { id: "test", name: "Test and extend", minutes: 8 },
      { id: "wrap_up", name: "Complexity and wrap-up", minutes: 5 },
    ],
    starter_code: STARTER,
    hidden_tests_stage: "test",
  },
  {
    id: "shared-case",
    title: "Support agents sharing one customer case",
    interview_type: "design",
    statement: "A company handles 2 million customer support cases a month. Design the system.",
    stages: [
      { id: "requirements", name: "Requirements", minutes: 7 },
      { id: "estimation", name: "Estimation", minutes: 7 },
      { id: "interfaces", name: "Interfaces and data model", minutes: 8 },
      { id: "architecture", name: "Architecture", minutes: 12 },
      { id: "deep_dive", name: "Deep dive", minutes: 8 },
      { id: "evaluation", name: "Evaluation plan", minutes: 5 },
      { id: "tradeoffs", name: "Trade-offs and failures", minutes: 8 },
    ],
    starter_code: null,
    hidden_tests_stage: null,
  },
  {
    id: "sample-sql",
    title: "Count each member's loans",
    interview_type: "sql",
    statement: "List each member's name and how many books they have borrowed.",
    stages: [
      { id: "clarify", name: "Clarify", minutes: 5 },
      { id: "query", name: "Write the query", minutes: 15 },
      { id: "wrap_up", name: "Wrap-up", minutes: 5 },
    ],
    starter_code: readSql("starter.sql"),
    hidden_tests_stage: "query",
    packages: ["duckdb"],
    data_sql: readSql("data.sql"),
  },
];

/** Each problem's visible and hidden tests. */
const TESTS: Record<string, { visible: string; hidden: string }> = {
  "token-budget": { visible: VISIBLE_TESTS, hidden: HIDDEN_TESTS },
  "sample-sql": { visible: readSql("tests_visible.py"), hidden: readSql("tests_hidden.py") },
};

// The one role the content folder has, with a round for each problem above, and a sample role
// for the SQL round, which no content problem uses yet.
const ROLES = [
  {
    id: "ai-engineering",
    title: "Senior Software Engineer (AI engineering)",
    levels: ["senior"],
    rounds: [
      { name: "Coding", problem_id: "token-budget" },
      { name: "System design", problem_id: "shared-case" },
    ],
  },
  {
    id: "data-sample",
    title: "Data (sample)",
    levels: ["senior"],
    rounds: [{ name: "SQL", problem_id: "sample-sql" }],
  },
  {
    // A role with two levels, for the first page's level step. The server allows a problem in
    // only one role; the fake reuses two to keep its problem list short.
    id: "backend-sample",
    title: "Backend (sample)",
    levels: ["mid", "senior"],
    rounds: [
      { name: "Coding", problem_id: "token-budget" },
      { name: "SQL", problem_id: "sample-sql" },
    ],
  },
];

const HINTS = [
  "Think about who may write to a case at the same time.",
  "Consider a version number on the case.",
  "Compare optimistic and pessimistic locking.",
];
const MINUTE = 60_000;

const config = {
  replyMode: "checked" as ReplyMode,
  /** Quiet minutes before a nudge offers a hint. 0 is off, so other tests see no offer. */
  hintOfferMinutes: 0,
  /** What an evaluation gives: a scorecard, a failure, a 30 quote scorecard, or no scoring. */
  scoring: "evaluated" as "evaluated" | "failed" | "big" | "off",
  scoringDelayMs: 1500,
};

const LABEL = "Scores are not yet validated against human interviewers.";
let nextEvaluationId = 1;

/** A scorecard whose quotes are the candidate's own turns, so each quote is in its event. */
function scorecardFor(s: Session, id: number, createdAtMs: number): Record<string, unknown> {
  if (config.scoring === "failed") {
    return {
      status: "failed",
      evaluation_id: id,
      created_at_ms: createdAtMs,
      label: LABEL,
      reasons: ["The model's answer did not match the rubric."],
    };
  }
  const turns = s.events.filter((e) => e.event.kind === "turn" && e.event.speaker === "candidate");
  const quotes = (n: number, from: number) =>
    turns.length === 0
      ? []
      : Array.from({ length: n }, (_, i) => {
          const e = turns[(from + i) % turns.length];
          const text = e?.event.text;
          return { seq: e?.seq ?? 0, quote: typeof text === "string" ? text : "" };
        });
  const big = config.scoring === "big";
  const names = big
    ? ["Requirements", "Estimation", "Interfaces", "Architecture", "Deep dive", "Trade-offs"]
    : ["Requirements", "Architecture"];
  const dimensions = names.map((name, i) => ({
    id: name.toLowerCase().replace(/\W+/g, "_"),
    name,
    level: i === 0 ? 3 : 2,
    confidence: i === 1 ? "low" : "high",
    run_levels: i === 1 ? [2, 3, 2] : [3, 3, 3],
    why_not_higher: [{ id: `${String(i)}_next`, question: "Did they name a failure mode?" }],
    caps_applied: [],
    signals: [
      {
        id: `${String(i)}_said`,
        question: "Did they ask about the load?",
        answer: "present",
        evidence: quotes(big ? 5 : 1, i),
        reason: "",
      },
    ],
  }));
  return {
    status: "evaluated",
    evaluation_id: id,
    created_at_ms: createdAtMs,
    models: ["fake:scorer"],
    rubric_id: s.problem.id,
    rubric_version: "2",
    label: LABEL,
    overall: { level: 2, areas_reached: dimensions.length, areas: dimensions.length },
    dimensions,
    unscored_strengths: [],
    integrity: {
      paste_count: s.events.filter((e) => e.event.signal === "paste").length,
      focus_loss_count: s.events.filter((e) => e.event.signal === "focus_loss").length,
    },
  };
}

/** Stores the evaluation that `rescore` started, after the fake delay. Ending starts none. */
function scoring(s: Session): void {
  tick(s);
  if (s.scoringSince !== null && Date.now() - s.scoringSince >= config.scoringDelayMs) {
    const id = nextEvaluationId++;
    const createdAtMs = Date.now();
    s.evaluations.push({ id, createdAtMs, card: scorecardFor(s, id, createdAtMs) });
    s.scoringSince = null;
  }
}

function evaluationOut(s: Session): Record<string, unknown> {
  const latest = s.evaluations.at(-1);
  const status =
    s.scoringSince !== null
      ? "running"
      : latest === undefined
        ? "not_started"
        : String(latest.card.status);
  return {
    status,
    evaluation_id: latest?.id ?? null,
    models: latest?.card.status === "evaluated" ? ["fake:scorer"] : [],
    created_at_ms: latest?.createdAtMs ?? null,
    attempts: s.evaluations.length,
  };
}

function scoringOn(): void {
  if (config.scoring === "off")
    throw new HttpError(503, "scoring_unavailable", "Scoring is not set up on this server.");
}
const sessions = new Map<string, Session>();

class HttpError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

// -- the session, rebuilt the way docs/session.md describes it ----------------------------

function elapsed(s: Session): number {
  return Date.now() - s.startedAt + s.offsetMs;
}

function append(s: Session, body: Omit<EventBody, "at_ms">, atMs = elapsed(s)): LoggedEvent {
  const e: LoggedEvent = { seq: s.events.length + 1, event: { ...body, at_ms: atMs } as EventBody };
  s.events.push(e);
  return e;
}

function stageEnds(s: Session): number {
  const stage = s.problem.stages[s.stageIndex];
  return s.stageStartMs + (stage ? stage.minutes : 0) * MINUTE;
}

function plannedMs(s: Session): number {
  return s.problem.stages.reduce((sum, st) => sum + st.minutes * MINUTE, 0);
}

/** Ends a session whose planned time is over, as the real service does on each read. */
function tick(s: Session): void {
  if (s.ended || elapsed(s) < plannedMs(s)) return;
  s.ended = true;
  append(s, { kind: "session_ended", reason: "timer" }, plannedMs(s));
}

/** Open once the session has left the hidden tests stage, or ended. */
function hiddenReleased(s: Session): boolean {
  const at = s.problem.stages.findIndex((st) => st.id === s.problem.hidden_tests_stage);
  return at !== -1 && (s.stageIndex > at || s.ended);
}

/** The one run an ended session takes: the hidden tests on the last code, if not yet run. */
function awaitedHiddenRun(s: Session): number | null {
  if (!s.ended || s.problem.hidden_tests_stage === null) return null;
  let last: number | null = null;
  const ran = new Set<unknown>();
  for (const { seq, event } of s.events) {
    if (event.kind === "code_snapshot") last = seq;
    else if (event.kind === "test_run" && event.suite === "hidden") ran.add(event.code_seq);
  }
  return last !== null && !ran.has(last) ? last : null;
}

function stateOut(s: Session): Record<string, unknown> {
  tick(s);
  const now = elapsed(s);
  const ends = s.ended ? null : stageEnds(s);
  return {
    stage: s.ended ? null : (s.problem.stages[s.stageIndex]?.id ?? null),
    stage_ends_ms: ends,
    session_ends_ms: ends === null ? null : plannedMs(s),
    elapsed_ms: s.ended ? (s.events.at(-1)?.event.at_ms ?? now) : now,
    hints_given: s.hints,
    hint_offer_open: s.offerOpen,
    hidden_tests_released: hiddenReleased(s),
    ended: s.ended,
  };
}

function sessionOut(s: Session): Record<string, unknown> {
  return {
    session_id: s.id,
    problem: s.problem,
    state: stateOut(s),
    mode: s.mode,
    job_level: s.jobLevel,
  };
}

function open(s: Session): void {
  tick(s);
  if (s.ended) throw new HttpError(409, "session_closed", "The interview is over.");
}

// -- requests -----------------------------------------------------------------------------

async function readBody(req: IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  for await (const chunk of req) chunks.push(chunk as Buffer);
  const text = Buffer.concat(chunks).toString("utf8");
  if (text === "") return {};
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new HttpError(422, "invalid_request", "body: not valid JSON");
  }
}

function fields(body: unknown, allowed: readonly string[]): Record<string, unknown> {
  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    throw new HttpError(422, "invalid_request", "body: expected an object");
  }
  const record = body as Record<string, unknown>;
  for (const key of Object.keys(record)) {
    if (!allowed.includes(key))
      throw new HttpError(422, "invalid_request", `body.${key}: extra field`);
  }
  return record;
}

function stringField(record: Record<string, unknown>, key: string): string {
  const value = record[key];
  if (typeof value !== "string")
    throw new HttpError(422, "invalid_request", `body.${key}: expected a string`);
  return value;
}

function send(res: ServerResponse, status: number, body: unknown): void {
  res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  res.end(JSON.stringify(body));
}

function sessionFor(id: string | undefined): Session {
  const s = id === undefined ? undefined : sessions.get(id);
  if (!s) throw new HttpError(404, "unknown_session", "No interview has this id.");
  return s;
}

const sleep = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms));

async function turn(s: Session, body: unknown, res: ServerResponse): Promise<void> {
  const text = stringField(fields(body, ["text"]), "text").trim();
  open(s);
  if (text.length === 0 || text.length > 20_000) {
    throw new HttpError(422, "refused", "A turn must hold 1 to 20,000 characters.");
  }
  const accepted = append(s, {
    kind: "turn",
    speaker: "candidate",
    text,
    source: "typed",
    corrects: null,
  });
  s.lastActivityMs = accepted.event.at_ms;
  res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store" });
  const frame = (f: { type: string } & Record<string, unknown>): void => {
    res.write(`event: ${f.type}\ndata: ${JSON.stringify(f)}\n\n`);
  };
  frame({ type: "accepted", event: accepted });

  if (s.offerOpen) {
    s.offerOpen = false;
    if (/^\s*yes\b/i.test(text) && s.hints < HINTS.length) {
      s.hints += 1;
      frame({
        type: "hint",
        event: append(s, { kind: "hint", level: s.hints, text: HINTS[s.hints - 1] }),
      });
    }
  } else if (/\bhint\b/i.test(text) && s.hints < HINTS.length) {
    s.offerOpen = true;
    s.lastOfferMs = elapsed(s);
    frame({
      type: "hint_offered",
      event: append(s, { kind: "probe", topic: "hint_offer", text: "Would you like a hint?" }),
    });
  } else {
    const reply = "Go on.";
    if (config.replyMode === "streamed") {
      for (const word of reply.split(" ")) {
        frame({ type: "delta", text: `${word} ` });
        await sleep(50);
      }
    }
    frame({
      type: "interviewer",
      event: append(s, {
        kind: "turn",
        speaker: "interviewer",
        text: reply,
        source: "typed",
        corrects: null,
      }),
    });
  }
  frame({ type: "done", state: stateOut(s) });
  res.end();
}

async function route(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const url = new URL(req.url ?? "/", "http://127.0.0.1");
  const method = req.method ?? "GET";
  const parts = url.pathname.split("/").filter(Boolean);

  if (parts[0] === "__fake") {
    if (method === "POST" && parts[1] === "config") {
      const body = fields(await readBody(req), [
        "reply_mode",
        "hint_offer_minutes",
        "scoring",
        "scoring_delay_ms",
      ]);
      if (typeof body.scoring === "string") config.scoring = body.scoring as typeof config.scoring;
      if (typeof body.scoring_delay_ms === "number") config.scoringDelayMs = body.scoring_delay_ms;
      if (typeof body.hint_offer_minutes === "number")
        config.hintOfferMinutes = body.hint_offer_minutes;
      if (body.reply_mode !== undefined) config.replyMode = body.reply_mode as ReplyMode;
      send(res, 200, config);
      return;
    }
    if (method === "POST" && parts[1] === "sessions" && parts[3] === "clock") {
      const s = sessionFor(parts[2]);
      const body = fields(await readBody(req), ["advance_ms"]);
      s.offsetMs += typeof body.advance_ms === "number" ? body.advance_ms : 0;
      send(res, 200, stateOut(s));
      return;
    }
    throw new HttpError(404, "not_found", "No such route.");
  }

  if (parts[0] !== "api") throw new HttpError(404, "not_found", "No such route.");
  const path = parts.slice(1);
  const allow = (expected: string): void => {
    if (method !== expected)
      throw new HttpError(405, "method_not_allowed", "The route does not take that method.");
  };

  if (path.length === 1 && path[0] === "health") {
    allow("GET");
    send(res, 200, { status: "ok" });
    return;
  }
  if (path.length === 1 && path[0] === "problems") {
    allow("GET");
    send(res, 200, { problems: PROBLEMS });
    return;
  }
  if (path.length === 1 && path[0] === "roles") {
    allow("GET");
    send(res, 200, { roles: ROLES });
    return;
  }
  if (path.length === 1 && path[0] === "export") {
    allow("GET");
    const transcripts = url.searchParams.get("transcripts") === "true";
    const all = [...sessions.values()].reverse();
    const body = {
      format: "interviewloop-export",
      version: 1,
      exported_at: new Date().toISOString(),
      transcripts_included: transcripts,
      sessions: all.map((s) => {
        const latest = s.evaluations.at(-1)?.card as
          { status: string; dimensions?: { id: string; level: number | null }[] } | undefined;
        return {
          session_id: s.id,
          problem_id: s.problem.id,
          started_at: new Date(s.startedAt).toISOString(),
          mode: s.mode,
          job_level: s.jobLevel,
          retry_of: s.retryOf,
          ended: s.ended,
          evaluation: latest ? latest.status : null,
          levels: Object.fromEntries((latest?.dimensions ?? []).map((d) => [d.id, d.level])),
          disputes: s.disputeList,
          feedback: s.feedback,
          transcript: transcripts
            ? s.events
                .filter((e) => e.event.kind === "turn")
                .map((e) => ({ seq: e.seq, speaker: e.event.speaker, text: e.event.text }))
            : null,
        };
      }),
    };
    res.writeHead(200, {
      "Content-Type": "application/json",
      "Content-Disposition": 'attachment; filename="interviewloop-export.json"',
    });
    res.end(JSON.stringify(body, null, 2));
    return;
  }
  if (path[0] !== "sessions") throw new HttpError(404, "not_found", "No such route.");

  if (path.length === 1 && method === "GET") {
    // Newest first, a page at a time, as GET /api/sessions in docs/api.md.
    const offset = Number(url.searchParams.get("offset") ?? "0");
    const limit = Number(url.searchParams.get("limit") ?? "50");
    if (
      !Number.isInteger(offset) ||
      offset < 0 ||
      !Number.isInteger(limit) ||
      limit < 1 ||
      limit > 200
    )
      throw new HttpError(422, "invalid_request", "query: offset or limit out of range");
    const all = [...sessions.values()].reverse();
    for (const s of all) tick(s);
    const page = all.slice(offset, offset + limit);
    send(res, 200, {
      sessions: page.map((s) => ({
        session_id: s.id,
        problem_id: s.problem.id,
        problem_title: s.problem.title,
        started_at: new Date(s.startedAt).toISOString(),
        mode: s.mode,
        job_level: s.jobLevel,
        ended: s.ended,
        evaluation: config.scoring === "off" ? null : evaluationOut(s).status,
        replay_seq: s.events.find((e) => e.event.kind !== "phase_entered")?.seq ?? null,
        retry_of: s.retryOf,
      })),
      next_offset: offset + limit < all.length ? offset + limit : null,
    });
    return;
  }
  if (path.length === 1) {
    allow("POST");
    const body = fields(await readBody(req), ["problem_id", "mode", "job_level"]);
    const problemId = stringField(body, "problem_id");
    const mode = body.mode ?? "text";
    if (mode !== "text" && mode !== "voice")
      throw new HttpError(422, "invalid_request", "body.mode: expected text or voice");
    const jobLevel = body.job_level ?? "senior";
    if (jobLevel !== "mid" && jobLevel !== "senior")
      throw new HttpError(422, "invalid_request", "body.job_level: expected mid or senior");
    const problem = PROBLEMS.find((p) => p.id === problemId);
    if (!problem) throw new HttpError(404, "unknown_problem", "No problem has this id.");
    const s: Session = {
      id: randomBytes(16).toString("hex"),
      problem,
      mode,
      jobLevel,
      startedAt: Date.now(),
      offsetMs: 0,
      events: [],
      stageIndex: 0,
      stageStartMs: 0,
      ended: false,
      hints: 0,
      offerOpen: false,
      lastActivityMs: 0,
      lastOfferMs: null,
      evaluations: [],
      scoringSince: null,
      disputes: 0,
      disputeList: [],
      retryOf: null,
      feedback: [],
    };
    append(s, { kind: "phase_entered", phase: problem.stages[0]?.id, reason: "start" }, 0);
    sessions.set(s.id, s);
    send(res, 201, sessionOut(s));
    return;
  }

  const s = sessionFor(path[1]);
  const action = path[2];
  if (path.length === 2) {
    allow("GET");
    send(res, 200, sessionOut(s));
    return;
  }
  if (path.length !== 3) throw new HttpError(404, "not_found", "No such route.");

  switch (action) {
    case "state":
      allow("GET");
      send(res, 200, stateOut(s));
      return;
    case "events": {
      allow("GET");
      tick(s);
      const after = Number(url.searchParams.get("after") ?? "0");
      send(res, 200, { events: s.events.filter((e) => e.seq > after) });
      return;
    }
    case "turn":
      allow("POST");
      await turn(s, await readBody(req), res);
      return;
    case "corrections": {
      allow("POST");
      const body = fields(await readBody(req), ["seq", "text"]);
      const text = stringField(body, "text").trim();
      open(s);
      const target = s.events.find((e) => e.seq === body.seq)?.event;
      if (
        target?.kind !== "turn" ||
        target.speaker !== "candidate" ||
        target.corrects !== null ||
        text === ""
      )
        throw new HttpError(422, "refused", "Only a turn the candidate said can be corrected.");
      send(
        res,
        201,
        append(s, {
          kind: "turn",
          speaker: "candidate",
          text,
          source: "typed",
          corrects: body.seq,
        }),
      );
      return;
    }
    case "code": {
      allow("POST");
      const body = fields(await readBody(req), ["code", "language"]);
      const code = stringField(body, "code");
      open(s);
      if (code.length > 100_000)
        throw new HttpError(422, "refused", "Code over 100,000 characters.");
      const language = typeof body.language === "string" ? body.language : "python";
      const snapshot = append(s, { kind: "code_snapshot", language, code });
      s.lastActivityMs = snapshot.event.at_ms;
      send(res, 201, snapshot);
      return;
    }
    case "evaluation":
      allow("GET");
      scoringOn();
      scoring(s);
      send(res, 200, evaluationOut(s));
      return;
    case "scorecard": {
      allow("GET");
      scoringOn();
      scoring(s);
      const wanted = url.searchParams.get("evaluation_id");
      const stored =
        wanted === null ? s.evaluations.at(-1) : s.evaluations.find((e) => String(e.id) === wanted);
      if (!stored) throw new HttpError(409, "evaluation_not_ready", "No evaluation is stored yet.");
      send(res, 200, stored.card);
      return;
    }
    case "rescore": {
      allow("POST");
      fields(await readBody(req), ["model"]);
      scoringOn();
      scoring(s);
      if (!s.ended) throw new HttpError(422, "refused", "The interview has not ended.");
      if (s.scoringSince !== null)
        throw new HttpError(409, "evaluation_running", "An evaluation is already running.");
      s.scoringSince = Date.now();
      send(res, 202, evaluationOut(s));
      return;
    }
    case "retry": {
      allow("POST");
      const again: Session = {
        ...s,
        id: randomBytes(16).toString("hex"),
        startedAt: Date.now(),
        offsetMs: 0,
        events: [],
        stageIndex: 0,
        stageStartMs: 0,
        ended: false,
        hints: 0,
        offerOpen: false,
        lastActivityMs: 0,
        lastOfferMs: null,
        evaluations: [],
        scoringSince: null,
        disputes: 0,
        disputeList: [],
        retryOf: s.id,
        feedback: [],
      };
      append(again, { kind: "phase_entered", phase: s.problem.stages[0]?.id, reason: "start" }, 0);
      sessions.set(again.id, again);
      send(res, 201, sessionOut(again));
      return;
    }
    case "feedback": {
      allow("POST");
      scoringOn();
      const body = fields(await readBody(req), ["rating", "text"]);
      const rating = body.rating;
      const text = stringField(body, "text");
      if (typeof rating !== "number" || !Number.isInteger(rating) || rating < 1 || rating > 5)
        throw new HttpError(422, "invalid_request", "body.rating: expected 1 to 5");
      if (text.length > 5000)
        throw new HttpError(422, "invalid_request", "body.text: at most 5,000 characters");
      const saved = {
        id: s.feedback.length + 1,
        rating,
        text: text.trim(),
        created_at_ms: Date.now(),
      };
      s.feedback.push(saved);
      send(res, 201, saved);
      return;
    }
    case "score-disputes": {
      allow("POST");
      const body = fields(await readBody(req), ["reason", "dimension_id"]);
      scoringOn();
      scoring(s);
      const latest = s.evaluations.at(-1);
      if (!latest) throw new HttpError(409, "evaluation_not_ready", "No evaluation is stored yet.");
      const reason = stringField(body, "reason");
      if (reason.length < 1 || reason.length > 2000)
        throw new HttpError(422, "refused", "A reason must hold 1 to 2,000 characters.");
      const dimension = typeof body.dimension_id === "string" ? body.dimension_id : null;
      s.disputes += 1;
      s.disputeList.push({ dimension_id: dimension, reason, created_at_ms: Date.now() });
      send(res, 201, {
        id: s.disputes,
        evaluation_id: latest.id,
        dimension_id: dimension,
        reason,
        created_at_ms: Date.now(),
      });
      return;
    }
    case "nudge": {
      allow("POST");
      tick(s);
      let offer: LoggedEvent | null = null;
      const quietFor = config.hintOfferMinutes * MINUTE;
      const now = elapsed(s);
      if (
        !s.ended &&
        quietFor > 0 &&
        !s.offerOpen &&
        s.hints < HINTS.length &&
        now - s.lastActivityMs >= quietFor &&
        (s.lastOfferMs === null || now - s.lastOfferMs >= quietFor)
      ) {
        s.offerOpen = true;
        s.lastOfferMs = now;
        offer = append(s, { kind: "probe", topic: "hint_offer", text: "Would you like a hint?" });
      }
      send(res, 200, { offer, state: stateOut(s) });
      return;
    }
    case "diagram": {
      allow("POST");
      const body = fields(await readBody(req), ["scene"]);
      const scene = body.scene;
      if (typeof scene !== "object" || scene === null || Array.isArray(scene)) {
        throw new HttpError(422, "invalid_request", "body.scene: expected an object");
      }
      open(s);
      // The real server measures Python's json.dumps, which is a little longer than this.
      if (Buffer.byteLength(JSON.stringify(scene)) > 1_000_000)
        throw new HttpError(422, "refused", "the drawing is larger than 1 MB");
      send(res, 201, append(s, { kind: "diagram", scene }));
      return;
    }
    case "integrity": {
      allow("POST");
      const body = fields(await readBody(req), ["signal", "chars", "duration_ms"]);
      const signal = body.signal;
      if (signal !== "paste" && signal !== "focus_loss") {
        throw new HttpError(422, "invalid_request", "body.signal: expected paste or focus_loss");
      }
      const count = (key: "chars" | "duration_ms"): number | null => {
        const value = body[key];
        if (value === undefined || value === null) return null;
        if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
          throw new HttpError(
            422,
            "invalid_request",
            `body.${key}: expected an integer of 0 or more`,
          );
        }
        return value;
      };
      const chars = count("chars");
      const durationMs = count("duration_ms");
      open(s);
      send(
        res,
        201,
        append(s, { kind: "integrity_signal", signal, chars, duration_ms: durationMs }),
      );
      return;
    }
    case "advance": {
      allow("POST");
      const from = stringField(fields(await readBody(req), ["from_stage"]), "from_stage");
      open(s);
      const current = s.problem.stages[s.stageIndex];
      if (current?.id === from) {
        if (s.stageIndex + 1 >= s.problem.stages.length) {
          throw new HttpError(
            422,
            "refused",
            "The last stage cannot be advanced. End the interview.",
          );
        }
        s.stageIndex += 1;
        s.stageStartMs = elapsed(s);
        append(s, {
          kind: "phase_entered",
          phase: s.problem.stages[s.stageIndex]?.id,
          reason: "candidate",
        });
      }
      send(res, 200, stateOut(s));
      return;
    }
    case "end":
      allow("POST");
      tick(s);
      if (!s.ended) {
        s.ended = true;
        append(s, { kind: "session_ended", reason: "candidate" });
      }
      send(res, 200, stateOut(s));
      return;
    case "visible-tests":
      allow("GET");
      if (!TESTS[s.problem.id]) throw new HttpError(404, "no_tests", "This problem has no tests.");
      send(res, 200, {
        suite: "visible",
        language: "python",
        source: TESTS[s.problem.id]?.visible,
      });
      return;
    case "test-runs": {
      allow("POST");
      const body = fields(await readBody(req), [
        "suite",
        "code_seq",
        "passed",
        "failed",
        "failures",
        "outcome",
      ]);
      const outcome = body.outcome ?? "ran";
      if (outcome !== "ran" && outcome !== "load_error" && outcome !== "timeout") {
        throw new HttpError(
          422,
          "invalid_request",
          "body.outcome: expected ran, load_error or timeout",
        );
      }
      const suite = body.suite;
      if (suite !== "visible" && suite !== "hidden") {
        throw new HttpError(422, "invalid_request", "body.suite: expected visible or hidden");
      }
      const count = (key: string): number => {
        const value = body[key];
        if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
          throw new HttpError(
            422,
            "invalid_request",
            `body.${key}: expected an integer of 0 or more`,
          );
        }
        return value;
      };
      const codeSeq = count("code_seq");
      const passed = count("passed");
      const failed = count("failed");
      const failures = body.failures ?? [];
      if (
        !Array.isArray(failures) ||
        failures.length > 200 ||
        !failures.every((f) => typeof f === "string" && f.length <= 500)
      ) {
        throw new HttpError(
          422,
          "invalid_request",
          "body.failures: expected at most 200 strings of at most 500 characters",
        );
      }
      tick(s);
      if (!(suite === "hidden" && codeSeq === awaitedHiddenRun(s))) open(s);
      if (suite === "hidden" && !hiddenReleased(s))
        throw new HttpError(403, "hidden_tests_locked", "The hidden tests are not open yet.");
      if (s.events[codeSeq - 1]?.event.kind !== "code_snapshot") {
        throw new HttpError(422, "refused", "code_seq is not a code snapshot of this session.");
      }
      send(
        res,
        201,
        append(s, {
          kind: "test_run",
          suite,
          code_seq: codeSeq,
          passed,
          failed,
          failures,
          provenance: "browser",
          outcome,
        }),
      );
      return;
    }
    case "hidden-tests":
      allow("GET");
      if (s.problem.hidden_tests_stage === null) {
        throw new HttpError(404, "no_tests", "This problem has no hidden tests.");
      }
      tick(s);
      if (!hiddenReleased(s))
        throw new HttpError(403, "hidden_tests_locked", "The hidden tests are not open yet.");
      send(res, 200, { suite: "hidden", language: "python", source: TESTS[s.problem.id]?.hidden });
      return;
    default:
      throw new HttpError(404, "not_found", "No such route.");
  }
}

const port = Number(process.env.FAKE_API_PORT ?? "8765");

createServer((req, res) => {
  route(req, res).catch((err: unknown) => {
    if (res.headersSent) {
      res.end();
      return;
    }
    if (err instanceof HttpError) {
      send(res, err.status, { error: { code: err.code, message: err.message } });
      return;
    }
    send(res, 500, { error: { code: "internal", message: "Something went wrong." } });
  });
}).listen(port, "127.0.0.1", () => {
  console.log(`fake InterviewLoop server on http://127.0.0.1:${port}`);
});
