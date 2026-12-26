import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiClient, ApiError, type Fetch } from "./client";
import type { Frame } from "./schemas";
import {
  codingProblem,
  designProblem,
  jsonResponse,
  failedScorecard,
  makeState,
  scorecard,
  sse,
  streamResponse,
  turn,
} from "../test/fixtures";

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function fakeFetch(answer: (call: Call) => Response): { fetch: Fetch; calls: Call[] } {
  const calls: Call[] = [];
  const fetch: Fetch = (url, init) => {
    const call = {
      url,
      method: init?.method ?? "GET",
      body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined,
    };
    calls.push(call);
    return Promise.resolve(answer(call));
  };
  return { fetch, calls };
}

describe("ApiClient", () => {
  it("starts a session and returns the checked session", async () => {
    const session = { session_id: "s1", problem: designProblem, state: makeState() };
    const { fetch, calls } = fakeFetch(() => jsonResponse(201, session));
    const result = await new ApiClient(fetch).createSession("shared-case");
    // A server before questions sends none, which reads as an empty list.
    expect(result).toEqual({ ...session, mode: "text", job_level: "senior", questions: [] });
    expect(calls).toEqual([
      {
        url: "/api/sessions",
        method: "POST",
        body: { problem_id: "shared-case", mode: "text", job_level: "senior" },
      },
    ]);
  });

  it("starts a session of several questions with problem_ids", async () => {
    const questions = [
      { index: 0, problem_id: "token-budget", title: "Budget", interview_type: "coding" },
      { index: 1, problem_id: "shared-case", title: "Shared case", interview_type: "design" },
    ];
    const session = {
      session_id: "s1",
      problem: codingProblem,
      state: makeState({ question_count: 2 }),
      mode: "text",
      job_level: "mid",
      questions,
    };
    const { fetch, calls } = fakeFetch(() => jsonResponse(201, session));
    const result = await new ApiClient(fetch).createSession(
      ["token-budget", "shared-case"],
      "text",
      "mid",
    );
    expect(result.questions).toEqual(questions);
    expect(calls[0]?.body).toEqual({
      problem_ids: ["token-budget", "shared-case"],
      mode: "text",
      job_level: "mid",
    });
  });

  it("moves to the next question and reads a question's tests by its index", async () => {
    const state = makeState({ question_index: 1, question_count: 2 });
    const suite = { suite: "hidden", language: "python", source: "def test_a(): ..." };
    const { fetch, calls } = fakeFetch((call) =>
      jsonResponse(200, call.url.includes("tests") ? suite : state),
    );
    const client = new ApiClient(fetch);
    expect((await client.nextQuestion("s1", 0)).question_index).toBe(1);
    await client.getHiddenTests("s1", 0);
    await client.getVisibleTests("s1");
    expect(calls.map((c) => [c.method, c.url, c.body])).toEqual([
      ["POST", "/api/sessions/s1/next-question", { from_question: 0 }],
      ["GET", "/api/sessions/s1/hidden-tests?question=0", undefined],
      ["GET", "/api/sessions/s1/visible-tests", undefined],
    ]);
  });

  it("lists the roles with their rounds", async () => {
    const roles = [
      {
        id: "ai-engineering",
        title: "Senior Software Engineer (AI engineering)",
        levels: ["senior"],
        rounds: [{ name: "Coding", problem_id: "token-budget" }],
      },
    ];
    const { fetch, calls } = fakeFetch(() => jsonResponse(200, { roles }));
    expect(await new ApiClient(fetch).roles()).toEqual(roles);
    expect(calls).toEqual([{ url: "/api/roles", method: "GET", body: undefined }]);
  });

  it("starts a spoken interview", async () => {
    const session = { session_id: "s1", problem: designProblem, state: makeState(), mode: "voice" };
    const { fetch, calls } = fakeFetch(() => jsonResponse(201, session));
    const result = await new ApiClient(fetch).createSession("shared-case", "voice");
    expect(result.mode).toBe("voice");
    expect(calls[0]?.body).toEqual({
      problem_id: "shared-case",
      mode: "voice",
      job_level: "senior",
    });
  });

  it("starts a session at the job level asked for", async () => {
    const session = {
      session_id: "s1",
      problem: designProblem,
      state: makeState(),
      job_level: "mid",
    };
    const { fetch, calls } = fakeFetch(() => jsonResponse(201, session));
    const result = await new ApiClient(fetch).createSession("shared-case", "text", "mid");
    expect(result.job_level).toBe("mid");
    expect(calls[0]?.body).toEqual({ problem_id: "shared-case", mode: "text", job_level: "mid" });
  });

  it("sends a correction of a turn and returns the recorded event", async () => {
    const recorded = {
      seq: 5,
      event: {
        kind: "turn",
        at_ms: 9,
        speaker: "candidate",
        text: "a reranker stage",
        source: "typed",
        corrects: 3,
      },
    };
    const { fetch, calls } = fakeFetch(() => jsonResponse(201, recorded));
    const event = await new ApiClient(fetch).correct("s1", 3, "a reranker stage");
    expect(event).toEqual(recorded);
    expect(calls).toEqual([
      {
        url: "/api/sessions/s1/corrections",
        method: "POST",
        body: { seq: 3, text: "a reranker stage" },
      },
    ]);
  });

  it("reads a page of past interviews, newest first", async () => {
    const page = {
      sessions: [
        {
          session_id: "s2",
          problem_id: "shared-case",
          problem_title: "Support agents sharing one customer case",
          started_at: "2026-12-21T10:00:00Z",
          mode: "voice",
          ended: true,
          evaluation: "evaluated",
          replay_seq: 2,
          retry_of: null,
          job_level: "mid",
          question_count: 2,
        },
      ],
      next_offset: 50,
    };
    const { fetch, calls } = fakeFetch(() => jsonResponse(200, page));
    const result = await new ApiClient(fetch).listSessions(50);
    expect(result).toEqual(page);
    expect(calls[0]?.url).toBe("/api/sessions?offset=50");
  });

  it("starts another attempt at an interview", async () => {
    const session = { session_id: "s2", problem: designProblem, state: makeState(), mode: "text" };
    const { fetch, calls } = fakeFetch(() => jsonResponse(201, session));
    const again = await new ApiClient(fetch).retry("s1");
    expect(again.session_id).toBe("s2");
    expect(calls[0]).toMatchObject({ url: "/api/sessions/s1/retry", method: "POST" });
  });

  it("sends feedback on an interview", async () => {
    const saved = { id: 1, rating: 4, text: "Useful.", created_at_ms: 5 };
    const { fetch, calls } = fakeFetch(() => jsonResponse(201, saved));
    expect(await new ApiClient(fetch).sendFeedback("s1", 4, "Useful.")).toEqual(saved);
    expect(calls[0]).toEqual({
      url: "/api/sessions/s1/feedback",
      method: "POST",
      body: { rating: 4, text: "Useful." },
    });
  });

  it("names the export address, with the transcript only when asked", () => {
    const client = new ApiClient(fakeFetch(() => jsonResponse(200, {})).fetch);
    expect(client.exportUrl(false)).toBe("/api/export?transcripts=false");
    expect(client.exportUrl(true)).toBe("/api/export?transcripts=true");
  });

  it("asks for events after a seq", async () => {
    const { fetch, calls } = fakeFetch(() =>
      jsonResponse(200, { events: [turn(4, "candidate", "hi")] }),
    );
    const events = await new ApiClient(fetch).getEvents("s1", 3);
    expect(events).toHaveLength(1);
    expect(calls[0]?.url).toBe("/api/sessions/s1/events?after=3");
  });

  it("sends a code snapshot and an integrity signal with no pasted text", async () => {
    const snapshot = {
      seq: 5,
      event: { kind: "code_snapshot", at_ms: 9, language: "python", code: "x" },
    };
    const signal = {
      seq: 6,
      event: { kind: "integrity_signal", at_ms: 9, signal: "paste", chars: 12, duration_ms: null },
    };
    const { fetch, calls } = fakeFetch((call) =>
      jsonResponse(201, call.url.endsWith("/code") ? snapshot : signal),
    );
    const client = new ApiClient(fetch);
    expect((await client.sendCode("s1", "x")).seq).toBe(5);
    expect((await client.sendIntegrity("s1", { signal: "paste", chars: 12 })).seq).toBe(6);
    expect(calls).toEqual([
      { url: "/api/sessions/s1/code", method: "POST", body: { code: "x", language: "python" } },
      { url: "/api/sessions/s1/integrity", method: "POST", body: { signal: "paste", chars: 12 } },
    ]);
  });

  it("nudges the interviewer and returns the offer it wrote, if any", async () => {
    const offer = {
      seq: 8,
      event: { kind: "probe", at_ms: 9, topic: "hint_offer", text: "Would you like a hint?" },
    };
    const state = makeState({ hint_offer_open: true });
    const { fetch, calls } = fakeFetch(() => jsonResponse(200, { offer, state }));
    expect(await new ApiClient(fetch).nudge("s1")).toEqual({ offer, state });
    expect(calls).toEqual([{ url: "/api/sessions/s1/nudge", method: "POST", body: undefined }]);
  });

  it("reads a nudge that wrote nothing", async () => {
    const state = makeState();
    const { fetch } = fakeFetch(() => jsonResponse(200, { offer: null, state }));
    expect((await new ApiClient(fetch).nudge("s1")).offer).toBeNull();
  });

  it("reads the evaluation status and the scorecard", async () => {
    const evaluation = {
      status: "evaluated",
      evaluation_id: 4,
      models: ["gemini:gemini-3-flash"],
      created_at_ms: 1,
      attempts: 1,
    };
    const { fetch, calls } = fakeFetch((call) =>
      jsonResponse(200, call.url.includes("/evaluation") ? evaluation : scorecard),
    );
    const client = new ApiClient(fetch);
    expect(await client.getEvaluation("s1")).toEqual(evaluation);
    expect(await client.getScorecard("s1")).toEqual(scorecard);
    expect(await client.getScorecard("s1", 4)).toEqual(scorecard);
    expect(calls.map((c) => c.url)).toEqual([
      "/api/sessions/s1/evaluation",
      "/api/sessions/s1/scorecard",
      "/api/sessions/s1/scorecard?evaluation_id=4",
    ]);
  });

  it("reads a failed scorecard, which holds no level", async () => {
    const { fetch } = fakeFetch(() => jsonResponse(200, failedScorecard));
    const card = await new ApiClient(fetch).getScorecard("s1");
    expect(card.status).toBe("failed");
  });

  it("refuses a scorecard with a level out of contract", async () => {
    const bad = { ...scorecard, dimensions: [{ ...scorecard.dimensions[0], level: "high" }] };
    const { fetch } = fakeFetch(() => jsonResponse(200, bad));
    await expect(new ApiClient(fetch).getScorecard("s1")).rejects.toMatchObject({
      code: "bad_response",
    });
  });

  it("asks for a rescore and sends a dispute", async () => {
    const evaluation = {
      status: "running",
      evaluation_id: 4,
      models: [],
      created_at_ms: null,
      attempts: 1,
    };
    const dispute = {
      id: 1,
      evaluation_id: 4,
      dimension_id: null,
      reason: "Too low",
      created_at_ms: 2,
    };
    const { fetch, calls } = fakeFetch((call) =>
      jsonResponse(
        call.url.endsWith("/rescore") ? 202 : 201,
        call.url.endsWith("/rescore") ? evaluation : dispute,
      ),
    );
    const client = new ApiClient(fetch);
    expect(await client.rescore("s1")).toEqual(evaluation);
    expect(await client.sendDispute("s1", "Too low", null)).toEqual(dispute);
    expect(calls).toEqual([
      { url: "/api/sessions/s1/rescore", method: "POST", body: { model: null } },
      {
        url: "/api/sessions/s1/score-disputes",
        method: "POST",
        body: { reason: "Too low", dimension_id: null },
      },
    ]);
  });

  it("sends a drawing as its scene", async () => {
    const scene = { type: "excalidraw", elements: [] };
    const event = { seq: 7, event: { kind: "diagram", at_ms: 9, scene } };
    const { fetch, calls } = fakeFetch(() => jsonResponse(201, event));
    expect((await new ApiClient(fetch).sendDiagram("s1", scene)).seq).toBe(7);
    expect(calls).toEqual([{ url: "/api/sessions/s1/diagram", method: "POST", body: { scene } }]);
  });

  it("reads the visible tests and records a test run", async () => {
    const suite = { suite: "visible", language: "python", source: "def test_a(): pass\n" };
    const event = {
      seq: 9,
      event: {
        kind: "test_run",
        at_ms: 5,
        suite: "visible",
        code_seq: 8,
        passed: 1,
        failed: 0,
        failures: [],
        provenance: "browser",
      },
    };
    const { fetch, calls } = fakeFetch((call) =>
      call.method === "GET" ? jsonResponse(200, suite) : jsonResponse(201, event),
    );
    const client = new ApiClient(fetch);
    expect(await client.getVisibleTests("s1")).toEqual(suite);
    const run = {
      suite: "visible" as const,
      code_seq: 8,
      passed: 1,
      failed: 0,
      failures: [],
      outcome: "ran" as const,
    };
    expect((await client.sendTestRun("s1", run)).seq).toBe(9);
    expect(calls).toEqual([
      { url: "/api/sessions/s1/visible-tests", method: "GET", body: undefined },
      { url: "/api/sessions/s1/test-runs", method: "POST", body: run },
    ]);
  });

  it("reads the hidden tests once they are open", async () => {
    const suite = { suite: "hidden", language: "python", source: "def test_h(): pass\n" };
    const { fetch, calls } = fakeFetch(() => jsonResponse(200, suite));
    expect(await new ApiClient(fetch).getHiddenTests("s1")).toEqual(suite);
    expect(calls[0]?.url).toBe("/api/sessions/s1/hidden-tests");
  });

  it("refuses a test suite out of contract", async () => {
    const { fetch } = fakeFetch(() =>
      jsonResponse(200, { suite: "secret", language: "python", source: "" }),
    );
    await expect(new ApiClient(fetch).getVisibleTests("s1")).rejects.toMatchObject({
      code: "bad_response",
    });
  });

  it("turns an error body into an ApiError with its code", async () => {
    const { fetch } = fakeFetch(() =>
      jsonResponse(409, { error: { code: "session_closed", message: "The interview is over." } }),
    );
    await expect(new ApiClient(fetch).end("s1")).rejects.toMatchObject({
      status: 409,
      code: "session_closed",
      message: "The interview is over.",
    });
  });

  it("refuses a success body that does not follow the contract", async () => {
    const { fetch } = fakeFetch(() => jsonResponse(200, { ...makeState(), ended: "no" }));
    await expect(new ApiClient(fetch).getState("s1")).rejects.toMatchObject({
      code: "bad_response",
    });
  });

  it("reports a network failure with its own code", async () => {
    const fetch: Fetch = () => Promise.reject(new TypeError("offline"));
    await expect(new ApiClient(fetch).health()).rejects.toMatchObject({ code: "network" });
  });

  it("hands each reply frame over in order and resolves with the done state", async () => {
    const accepted = { type: "accepted", event: turn(7, "candidate", "Hello") };
    const frames = [
      accepted,
      { type: "delta", text: "Go " },
      { type: "delta", text: "on." },
      { type: "interviewer", event: turn(8, "interviewer", "Go on.") },
      { type: "done", state: makeState({ elapsed_ms: 61_000 }) },
    ];
    const text = frames.map(sse).join("");
    // Split the body in awkward places, as a network would.
    const { fetch, calls } = fakeFetch(() =>
      streamResponse([text.slice(0, 13), text.slice(13, 90), text.slice(90)]),
    );
    const seen: Frame["type"][] = [];
    const state = await new ApiClient(fetch).sendTurn("s1", "Hello", (f) => seen.push(f.type));
    expect(seen).toEqual(["accepted", "delta", "delta", "interviewer", "done"]);
    expect(state.elapsed_ms).toBe(61_000);
    expect(calls[0]).toEqual({
      url: "/api/sessions/s1/turn",
      method: "POST",
      body: { text: "Hello" },
    });
  });

  it("rejects a refused turn before any frame", async () => {
    const { fetch } = fakeFetch(() =>
      jsonResponse(422, { error: { code: "refused", message: "The turn is empty." } }),
    );
    const seen: Frame[] = [];
    await expect(
      new ApiClient(fetch).sendTurn("s1", " ", (f) => seen.push(f)),
    ).rejects.toBeInstanceOf(ApiError);
    expect(seen).toEqual([]);
  });

  it("rejects a stream that ends without done", async () => {
    const { fetch } = fakeFetch(() =>
      streamResponse([
        sse({ type: "accepted", event: turn(1, "candidate", "x") } as { type: string }),
      ]),
    );
    await expect(new ApiClient(fetch).sendTurn("s1", "x", () => undefined)).rejects.toMatchObject({
      code: "stream_ended",
    });
  });

  it("rejects a frame out of contract", async () => {
    const { fetch } = fakeFetch(() =>
      streamResponse(['event: delta\ndata: {"type": "delta"}\n\n']),
    );
    await expect(new ApiClient(fetch).sendTurn("s1", "x", () => undefined)).rejects.toMatchObject({
      code: "bad_response",
    });
  });
});

/** A server that takes the request and never answers. As in a browser, giving up rejects. */
const hungFetch: Fetch = (_url, init) =>
  new Promise((_resolve, reject) => {
    init?.signal?.addEventListener("abort", () => {
      reject(new DOMException("aborted", "AbortError"));
    });
  });

/** A 200 whose body stays open until the test closes it. Giving up breaks the body. */
function openBody(): { fetch: Fetch; send: (text: string) => void; close: () => void } {
  const encoder = new TextEncoder();
  const held: { body?: ReadableStreamDefaultController<Uint8Array> } = {};
  const fetch: Fetch = (_url, init) => {
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        held.body = controller;
        init?.signal?.addEventListener("abort", () => {
          controller.error(new DOMException("aborted", "AbortError"));
        });
      },
    });
    return Promise.resolve(new Response(body, { status: 200 }));
  };
  return {
    fetch,
    send: (text) => held.body?.enqueue(encoder.encode(text)),
    close: () => held.body?.close(),
  };
}

/** What a call has come to so far: `pending`, its value, or its error. */
function watch(call: Promise<unknown>): { now: unknown } {
  const seen: { now: unknown } = { now: "pending" };
  call.then(
    (value) => {
      seen.now = value;
    },
    (err: unknown) => {
      seen.now = err;
    },
  );
  return seen;
}

describe("ApiClient time limits", () => {
  const ACCEPTED = sse({ type: "accepted", event: turn(7, "candidate", "Hello") } as {
    type: string;
  });

  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("gives up a request that is not answered in 30 seconds", async () => {
    const call = watch(new ApiClient(hungFetch).getState("s1"));
    await vi.advanceTimersByTimeAsync(29_900);
    expect(call.now).toBe("pending");
    await vi.advanceTimersByTimeAsync(200);
    expect(call.now).toBeInstanceOf(ApiError);
    expect(call.now).toMatchObject({
      status: 0,
      code: "timeout",
      message: "The server did not answer in time.",
    });
  });

  it("gives up an answer whose body stops partway", async () => {
    const server = openBody();
    const call = watch(new ApiClient(server.fetch).getState("s1"));
    await vi.advanceTimersByTimeAsync(0);
    server.send('{"stage":');
    await vi.advanceTimersByTimeAsync(30_100);
    expect(call.now).toMatchObject({ code: "timeout" });
  });

  it("says what a second try means when a write is not answered", async () => {
    const client = new ApiClient(hungFetch);
    const calls = {
      code: watch(client.sendCode("s1", "x = 1")),
      end: watch(client.end("s1")),
      next: watch(client.nextQuestion("s1", 0)),
      start: watch(client.createSession("shared-case")),
      again: watch(client.retry("s1")),
      score: watch(client.rescore("s1")),
      feedback: watch(client.sendFeedback("s1", 4, "Good")),
      dispute: watch(client.sendDispute("s1", "I did.", null)),
    };
    await vi.advanceTimersByTimeAsync(30_100);
    const says = (words: RegExp): object => ({
      code: "timeout",
      message: expect.stringMatching(words) as unknown,
    });
    expect(calls.code.now).toMatchObject(says(/may still have been saved/));
    expect(calls.end.now).toMatchObject(says(/safe to try again/));
    expect(calls.next.now).toMatchObject(says(/safe to try again/));
    expect(calls.start.now).toMatchObject(says(/may still have started.*Your interviews/));
    expect(calls.again.now).toMatchObject(says(/may still have started.*Your interviews/));
    expect(calls.score.now).toMatchObject(says(/may still have started.*cost money/));
    expect(calls.feedback.now).toMatchObject(says(/second copy/));
    expect(calls.dispute.now).toMatchObject(says(/second copy/));
  });

  it("gives up a turn the server never takes, and says it may be saved", async () => {
    const call = watch(new ApiClient(hungFetch).sendTurn("s1", "Hello", () => undefined));
    await vi.advanceTimersByTimeAsync(30_100);
    expect(call.now).toMatchObject({
      code: "timeout",
      message: expect.stringMatching(/may still have been saved.*Reload/) as unknown,
    });
  });

  it("gives up a reply after 240 seconds of silence, and says the turn is saved", async () => {
    const server = openBody();
    const seen: Frame["type"][] = [];
    const call = watch(
      new ApiClient(server.fetch).sendTurn("s1", "Hello", (f) => seen.push(f.type)),
    );
    await vi.advanceTimersByTimeAsync(0);
    server.send(ACCEPTED);
    await vi.advanceTimersByTimeAsync(239_900);
    expect(seen).toEqual(["accepted"]);
    expect(call.now).toBe("pending");
    await vi.advanceTimersByTimeAsync(200);
    expect(call.now).toMatchObject({
      code: "timeout",
      message: expect.stringMatching(/Your message is saved/) as unknown,
    });
  });

  it("does not ask for another message when only the end of the reply is missing", async () => {
    const server = openBody();
    const call = watch(new ApiClient(server.fetch).sendTurn("s1", "Hello", () => undefined));
    await vi.advanceTimersByTimeAsync(0);
    server.send(ACCEPTED);
    server.send(sse({ type: "interviewer", event: turn(8, "interviewer", "Go on.") } as Frame));
    await vi.advanceTimersByTimeAsync(240_100);
    expect(call.now).toMatchObject({
      code: "timeout",
      message: expect.stringMatching(/reply above is saved/) as unknown,
    });
  });

  it("keeps a long reply that keeps sending", async () => {
    const server = openBody();
    const call = watch(new ApiClient(server.fetch).sendTurn("s1", "Hello", () => undefined));
    await vi.advanceTimersByTimeAsync(0);
    server.send(ACCEPTED);
    for (let i = 0; i < 5; i++) {
      await vi.advanceTimersByTimeAsync(200_000);
      server.send(sse({ type: "delta", text: "more " } as Frame));
    }
    await vi.advanceTimersByTimeAsync(200_000);
    expect(call.now).toBe("pending");
    server.send(sse({ type: "done", state: makeState({ elapsed_ms: 61_000 }) } as Frame));
    server.close();
    await vi.advanceTimersByTimeAsync(0);
    expect(call.now).toMatchObject({ elapsed_ms: 61_000 });
  });
});
