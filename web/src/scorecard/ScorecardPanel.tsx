// The scorecard of an ended interview. Scoring costs a model call, so it starts only when the
// candidate asks. The page polls the evaluation until it is done, then shows the scorecard, and
// offers a rescore and a "this score is wrong" form.

import { useEffect, useLayoutEffect, useRef, useState, type SubmitEvent } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { Scorecard } from "../api/schemas";
import { ScorecardView } from "./ScorecardView";
import { disputeTargets, POLL_MS, pollStep } from "./view";

type Phase =
  | { kind: "loading" }
  | { kind: "not_started" }
  | { kind: "running" }
  | { kind: "shown"; card: Scorecard; receivedAt: number }
  | { kind: "unavailable" };

function message(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong.";
}

export function ScorecardPanel({ client, sessionId }: { client: ApiClient; sessionId: string }) {
  const [phase, setPhase] = useState<Phase>({ kind: "loading" });
  const [problem, setProblem] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const [renderMs, setRenderMs] = useState<number | null>(null);
  const [asking, setAsking] = useState(false);

  // Poll until the latest evaluation has finished, then read its scorecard. It polls while none
  // is started too, as another tab may start one. A new round starts after asking for one.
  useEffect(() => {
    const run = { stopped: false };
    // A function, so each check reads the flag again after an await.
    const stopped = (): boolean => run.stopped;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async (): Promise<void> => {
      try {
        const evaluation = await client.getEvaluation(sessionId);
        if (stopped()) return;
        const step = pollStep(evaluation);
        if (step === "show" && evaluation.evaluation_id !== null) {
          const card = await client.getScorecard(sessionId, evaluation.evaluation_id);
          if (stopped()) return;
          setProblem(null);
          setPhase({ kind: "shown", card, receivedAt: performance.now() });
          return;
        }
        setPhase((p) =>
          p.kind === "shown" ? p : { kind: step === "offer" ? "not_started" : "running" },
        );
      } catch (err) {
        if (stopped()) return;
        if (err instanceof ApiError && err.code === "scoring_unavailable") {
          setPhase({ kind: "unavailable" });
          return;
        }
        setProblem(message(err));
      }
      timer = setTimeout(() => void tick(), POLL_MS);
    };
    void tick();
    return () => {
      run.stopped = true;
      clearTimeout(timer);
    };
  }, [client, sessionId, round]);

  // How long the scorecard took to render once it arrived, for the performance check.
  const shown = phase.kind === "shown" ? phase : null;
  useLayoutEffect(() => {
    if (shown) setRenderMs(Math.round(performance.now() - shown.receivedAt));
  }, [shown]);

  // "Evaluate now" and "Score again" both ask for one evaluation of the ended interview.
  const evaluate = async (): Promise<void> => {
    setAsking(true);
    setProblem(null);
    try {
      await client.rescore(sessionId);
    } catch (err) {
      // One already runs, started elsewhere, so wait for it like our own.
      if (!(err instanceof ApiError && err.code === "evaluation_running")) {
        setProblem(message(err));
        setAsking(false);
        return;
      }
    }
    setPhase({ kind: "running" });
    setRenderMs(null);
    setRound((r) => r + 1);
    setAsking(false);
  };

  return (
    <section
      className="scorecard"
      aria-label="Scorecard"
      id="scorecard"
      data-testid="scorecard"
      data-render-ms={renderMs ?? undefined}
    >
      <h2>Your scorecard</h2>
      {phase.kind === "unavailable" && (
        <p role="status">Scoring is turned off on this server, so there is no scorecard.</p>
      )}
      {phase.kind === "not_started" && (
        <>
          <p>This interview is not scored yet. Scoring calls a model and can cost money.</p>
          <div className="scorecard-actions">
            <button
              type="button"
              className="primary"
              disabled={asking}
              onClick={() => void evaluate()}
            >
              Evaluate now
            </button>
          </div>
        </>
      )}
      {phase.kind === "running" && (
        <p role="status" className="scorecard-waiting">
          <span className="spinner" aria-hidden="true" />
          Scoring your interview. This can take a minute.
        </p>
      )}
      {shown && (
        <>
          <ScorecardView sessionId={sessionId} card={shown.card} />
          <div className="scorecard-actions">
            <button type="button" disabled={asking} onClick={() => void evaluate()}>
              Score again
            </button>
          </div>
          <DisputeForm client={client} sessionId={sessionId} card={shown.card} />
        </>
      )}
      {problem && (
        <p className="scorecard-problem" role="status">
          {problem}
        </p>
      )}
    </section>
  );
}

function DisputeForm({
  client,
  sessionId,
  card,
}: {
  client: ApiClient;
  sessionId: string;
  card: Scorecard;
}) {
  const [reason, setReason] = useState("");
  const [dimension, setDimension] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "sent">("idle");
  const [problem, setProblem] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const targets = disputeTargets(card);

  const submit = async (e: SubmitEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault();
    const text = reason.trim();
    if (text.length === 0) {
      setProblem("Write why you think the score is wrong.");
      box.current?.focus();
      return;
    }
    setStatus("sending");
    try {
      const target = targets.find((t) => t.value === dimension);
      await client.sendDispute(
        sessionId,
        text,
        target?.dimensionId ?? null,
        target?.question ?? null,
      );
      setStatus("sent");
      setProblem(null);
      setReason("");
    } catch (err) {
      setStatus("idle");
      setProblem(message(err));
    }
  };

  return (
    <form className="dispute" onSubmit={(e) => void submit(e)} aria-label="This score is wrong">
      <h3>This score is wrong</h3>
      {targets.length > 0 && (
        <label>
          About{" "}
          <select
            value={dimension}
            onChange={(e) => {
              setDimension(e.target.value);
            }}
          >
            <option value="">The whole scorecard</option>
            {targets.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        Why
        <textarea
          ref={box}
          value={reason}
          maxLength={2000}
          onChange={(e) => {
            setReason(e.target.value);
            if (status === "sent") setStatus("idle");
          }}
        />
      </label>
      <button type="submit" disabled={status === "sending"}>
        Send
      </button>
      {status === "sent" && (
        <p role="status">Your reason is saved. It doesn&apos;t change the score.</p>
      )}
      {problem && (
        <p className="scorecard-problem" role="status">
          {problem}
        </p>
      )}
    </form>
  );
}
