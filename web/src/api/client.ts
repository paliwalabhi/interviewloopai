// The typed client for docs/api.md. Every response is checked before the app sees it.

import { DecodeError, type Decoder, decode } from "./decode";
import {
  type Dispute,
  disputeDecoder,
  type Evaluation,
  evaluationDecoder,
  type Scorecard,
  scorecardDecoder,
  errorBodyDecoder,
  type Feedback,
  feedbackDecoder,
  eventDecoder,
  eventListDecoder,
  type Frame,
  healthDecoder,
  type LogEvent,
  type Nudge,
  nudgeDecoder,
  type JobLevel,
  type Problem,
  type Role,
  problemListDecoder,
  roleListDecoder,
  type Session,
  type SessionList,
  sessionListDecoder,
  type SessionState,
  sessionDecoder,
  stateDecoder,
  type TestSuite,
  testSuiteDecoder,
} from "./schemas";
import type { BrowserTestRun } from "../runner/testRun";
import { EventStreamParser, toFrame } from "./sse";

export type Fetch = (input: string, init?: RequestInit) => Promise<Response>;

/** An error the server answered with, or one of the browser's own codes below. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

/** Codes the browser uses when the server cannot be reached or answers out of contract. */
export const CLIENT_CODES = {
  network: "network",
  badResponse: "bad_response",
  streamEnded: "stream_ended",
} as const;

export class ApiClient {
  private readonly fetchFn: Fetch;
  private readonly base: string;

  constructor(fetchFn: Fetch, base = "") {
    this.fetchFn = fetchFn;
    this.base = base;
  }

  async health(): Promise<"ok"> {
    return (await this.json("GET", "/api/health", healthDecoder)).status;
  }

  async problems(): Promise<Problem[]> {
    return (await this.json("GET", "/api/problems", problemListDecoder)).problems;
  }

  async roles(): Promise<Role[]> {
    return (await this.json("GET", "/api/roles", roleListDecoder)).roles;
  }

  /** One problem, or a list of them asked one after another as the session's questions. */
  createSession(
    problemId: string | readonly string[],
    mode: "text" | "voice" = "text",
    jobLevel: JobLevel = "senior",
  ): Promise<Session> {
    const problem =
      typeof problemId === "string" ? { problem_id: problemId } : { problem_ids: [...problemId] };
    return this.json("POST", "/api/sessions", sessionDecoder, {
      ...problem,
      mode,
      job_level: jobLevel,
    });
  }

  /** Leaves question `fromQuestion` for the next one. A repeat does nothing. */
  nextQuestion(sessionId: string, fromQuestion: number): Promise<SessionState> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/next-question`, stateDecoder, {
      from_question: fromQuestion,
    });
  }

  /** New words for an earlier candidate turn. Both stay in the log. */
  correct(sessionId: string, seq: number, text: string): Promise<LogEvent> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/corrections`, eventDecoder, {
      seq,
      text,
    });
  }

  /** A page of past interviews, newest first. */
  listSessions(offset = 0): Promise<SessionList> {
    return this.json("GET", `/api/sessions?offset=${String(offset)}`, sessionListDecoder);
  }

  /** "Try again": a new session of the same questions, as another attempt. */
  retry(sessionId: string): Promise<Session> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/retry`, sessionDecoder);
  }

  sendFeedback(sessionId: string, rating: number, text: string): Promise<Feedback> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/feedback`, feedbackDecoder, {
      rating,
      text,
    });
  }

  /** The address of the export file. Opened as a download, so it is not read here. */
  exportUrl(transcripts: boolean): string {
    return `${this.base}/api/export?transcripts=${String(transcripts)}`;
  }

  getSession(sessionId: string): Promise<Session> {
    return this.json("GET", `/api/sessions/${enc(sessionId)}`, sessionDecoder);
  }

  getState(sessionId: string): Promise<SessionState> {
    return this.json("GET", `/api/sessions/${enc(sessionId)}/state`, stateDecoder);
  }

  async getEvents(sessionId: string, after = 0): Promise<LogEvent[]> {
    const path = `/api/sessions/${enc(sessionId)}/events?after=${after}`;
    return (await this.json("GET", path, eventListDecoder)).events;
  }

  end(sessionId: string): Promise<SessionState> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/end`, stateDecoder);
  }

  /** Where the session's latest evaluation stands. Poll it after the end. */
  getEvaluation(sessionId: string): Promise<Evaluation> {
    return this.json("GET", `/api/sessions/${enc(sessionId)}/evaluation`, evaluationDecoder);
  }

  /** The latest scorecard, or the one of `evaluationId`. 409 while none is stored. */
  getScorecard(sessionId: string, evaluationId?: number): Promise<Scorecard> {
    const query = evaluationId === undefined ? "" : `?evaluation_id=${String(evaluationId)}`;
    return this.json("GET", `/api/sessions/${enc(sessionId)}/scorecard${query}`, scorecardDecoder);
  }

  /** Evaluates the ended session again with the default model. Every older evaluation stays. */
  rescore(sessionId: string): Promise<Evaluation> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/rescore`, evaluationDecoder, {
      model: null,
    });
  }

  /** "This score is wrong": stores the reason. It changes no score. With several questions,
   * `question` names the one whose rubric has the dimension. */
  sendDispute(
    sessionId: string,
    reason: string,
    dimensionId: string | null,
    question: number | null = null,
  ): Promise<Dispute> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/score-disputes`, disputeDecoder, {
      reason,
      dimension_id: dimensionId,
      ...(question === null ? {} : { question }),
    });
  }

  /** Lets the interviewer offer a hint after quiet time. It writes at most one offer. */
  nudge(sessionId: string): Promise<Nudge> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/nudge`, nudgeDecoder);
  }

  sendCode(sessionId: string, code: string, language = "python"): Promise<LogEvent> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/code`, eventDecoder, {
      code,
      language,
    });
  }

  /** Saves the drawing: the Excalidraw scene, at most 1 MB as the server measures it. */
  sendDiagram(sessionId: string, scene: Record<string, unknown>): Promise<LogEvent> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/diagram`, eventDecoder, { scene });
  }

  /** The visible tests of the open question, or of `question`. A design question answers 404
   * `no_tests`. */
  getVisibleTests(sessionId: string, question?: number): Promise<TestSuite> {
    const path = `/api/sessions/${enc(sessionId)}/visible-tests${questionQuery(question)}`;
    return this.json("GET", path, testSuiteDecoder);
  }

  /** The hidden tests, once the session has released them. Before then the server answers 403.
   * A finished question's are open. */
  getHiddenTests(sessionId: string, question?: number): Promise<TestSuite> {
    const path = `/api/sessions/${enc(sessionId)}/hidden-tests${questionQuery(question)}`;
    return this.json("GET", path, testSuiteDecoder);
  }

  /** Records a test run from the browser. The server marks its provenance as `browser`. */
  sendTestRun(sessionId: string, run: BrowserTestRun): Promise<LogEvent> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/test-runs`, eventDecoder, run);
  }

  /** Records a paste or a focus loss. A paste sends its length, never its text. */
  sendIntegrity(
    sessionId: string,
    signal: { signal: "paste"; chars: number } | { signal: "focus_loss"; duration_ms: number },
  ): Promise<LogEvent> {
    return this.json("POST", `/api/sessions/${enc(sessionId)}/integrity`, eventDecoder, signal);
  }

  /**
   * Sends a candidate turn and hands each reply frame to `onFrame` as it arrives.
   * Resolves with the state from the `done` frame. A refused turn rejects before any frame.
   */
  async sendTurn(
    sessionId: string,
    text: string,
    onFrame: (frame: Frame) => void,
  ): Promise<SessionState> {
    const response = await this.request("POST", `/api/sessions/${enc(sessionId)}/turn`, { text });
    if (!response.ok) throw await errorFrom(response);
    if (!response.body) throw badResponse("The reply had no body.");
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    const parser = new EventStreamParser();
    const result: { state: SessionState | null } = { state: null };
    const handle = (frames: ReturnType<EventStreamParser["push"]>): void => {
      for (const raw of frames) {
        const frame = checked(() => toFrame(raw));
        if (frame.type === "done") result.state = frame.state;
        onFrame(frame);
      }
    };
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      handle(parser.push(value));
    }
    handle(parser.end());
    if (result.state === null) {
      throw new ApiError(0, CLIENT_CODES.streamEnded, "The reply ended before it finished.");
    }
    return result.state;
  }

  private async json<T>(
    method: string,
    path: string,
    decoder: Decoder<T>,
    body?: unknown,
  ): Promise<T> {
    const response = await this.request(method, path, body);
    if (!response.ok) throw await errorFrom(response);
    const json = await readJson(response);
    return checked(() => decode(decoder, json));
  }

  private async request(method: string, path: string, body?: unknown): Promise<Response> {
    const init: RequestInit = { method, headers: { Accept: "application/json" } };
    if (body !== undefined) {
      init.headers = { Accept: "application/json", "Content-Type": "application/json" };
      init.body = JSON.stringify(body);
    }
    try {
      return await this.fetchFn(this.base + path, init);
    } catch {
      throw new ApiError(0, CLIENT_CODES.network, "The server could not be reached.");
    }
  }
}

function enc(sessionId: string): string {
  return encodeURIComponent(sessionId);
}

function questionQuery(question: number | undefined): string {
  return question === undefined ? "" : `?question=${String(question)}`;
}

function badResponse(message: string): ApiError {
  return new ApiError(0, CLIENT_CODES.badResponse, message);
}

function checked<T>(run: () => T): T {
  try {
    return run();
  } catch (err) {
    if (err instanceof DecodeError)
      throw badResponse(`The server's answer was not understood (${err.message}).`);
    throw err;
  }
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return (await response.json()) as unknown;
  } catch {
    throw badResponse("The server's answer was not JSON.");
  }
}

async function errorFrom(response: Response): Promise<ApiError> {
  let json: unknown;
  try {
    json = (await response.json()) as unknown;
  } catch {
    return new ApiError(
      response.status,
      CLIENT_CODES.badResponse,
      "The server answered with an error.",
    );
  }
  try {
    const { error } = decode(errorBodyDecoder, json);
    return new ApiError(response.status, error.code, error.message);
  } catch {
    return new ApiError(
      response.status,
      CLIENT_CODES.badResponse,
      "The server answered with an error.",
    );
  }
}
