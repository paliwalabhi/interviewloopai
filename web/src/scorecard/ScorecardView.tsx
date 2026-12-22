// A scorecard as the candidate reads it. Every quote links to the event it came from.

import type { DimensionScore, EvaluatedScorecard, Scorecard } from "../api/schemas";
import { levelText, plural, quoteHref } from "./view";

function Quote({
  sessionId,
  seq,
  quote,
  corrected,
}: {
  sessionId: string;
  seq: number;
  quote: string;
  corrected: boolean;
}) {
  return (
    <li>
      <a className="quote" href={quoteHref(sessionId, seq)} data-seq={seq}>
        “{quote}”
      </a>
      {corrected && (
        <span className="quote-corrected" data-corrected="true">
          {" "}
          (words corrected during the interview)
        </span>
      )}
    </li>
  );
}

function Dimension({ sessionId, d }: { sessionId: string; d: DimensionScore }) {
  const present = d.signals.filter((s) => s.answer === "present");
  return (
    <section className="dimension" aria-label={d.name} data-dimension={d.id}>
      <h3>
        {d.name}: <span className="level">{levelText(d.level)}</span>
        {d.level !== null && d.confidence === "low" && (
          <span className="confidence"> Low confidence: the three scoring runs disagreed.</span>
        )}
      </h3>
      {d.caps_applied.length > 0 && (
        <ul className="caps" aria-label="What held the level down">
          {d.caps_applied.map((cap) => (
            <li key={cap}>{cap}</li>
          ))}
        </ul>
      )}
      {present.length > 0 && (
        <ul className="signals" aria-label="What you did">
          {present.map((s) => (
            <li key={s.id}>
              {s.question}
              <ul className="quotes">
                {s.evidence.map((e) => (
                  <Quote key={`${String(e.seq)}:${e.quote}`} sessionId={sessionId} {...e} />
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      {d.why_not_higher.length > 0 && (
        <div className="why-not-higher">
          <p>For a higher level:</p>
          <ul>
            {d.why_not_higher.map((m) => (
              <li key={m.id}>{m.question}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function Evaluated({ sessionId, card }: { sessionId: string; card: EvaluatedScorecard }) {
  const { paste_count: pastes, focus_loss_count: losses } = card.integrity;
  return (
    <>
      <section className="overall" aria-label="Overall">
        <h3>
          Overall: <span className="level">{levelText(card.overall.level)}</span>
        </h3>
        <p>
          {card.overall.areas_reached} of {card.overall.areas} areas reached. An area you did not
          reach counts as level 1 here.
        </p>
      </section>
      {card.dimensions.map((d) => (
        <Dimension key={d.id} sessionId={sessionId} d={d} />
      ))}
      {card.unscored_strengths.length > 0 && (
        <section className="strengths" aria-label="Other strengths">
          <h3>Other strengths, not scored</h3>
          <ul>
            {card.unscored_strengths.map((s) => (
              <li key={s.text}>
                {s.text}
                <ul className="quotes">
                  {s.evidence.map((e) => (
                    <Quote key={`${String(e.seq)}:${e.quote}`} sessionId={sessionId} {...e} />
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </section>
      )}
      {card.redirects.length > 0 && (
        <section className="redirects" aria-label="Redirects">
          <h3>Redirects</h3>
          <p>Questions the interviewer asked to point you back to the problem. Not scored.</p>
          <ul>
            {card.redirects.map((r) => (
              <li key={r.seq}>
                <a href={quoteHref(sessionId, r.seq)} data-seq={r.seq}>
                  {r.text}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="integrity">
        Recorded, never scored: {plural(pastes, "paste", "pastes")} and{" "}
        {plural(losses, "focus loss", "focus losses")}.
      </p>
    </>
  );
}

export function ScorecardView({ sessionId, card }: { sessionId: string; card: Scorecard }) {
  return (
    <div className="scorecard-body" data-evaluation={card.evaluation_id} data-status={card.status}>
      <p className="scorecard-label">{card.label}</p>
      {card.status === "failed" ? (
        <div className="scorecard-failed" role="status">
          <p>The scoring failed, so this attempt has no score.</p>
          <ul>
            {card.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
      ) : (
        <Evaluated sessionId={sessionId} card={card} />
      )}
    </div>
  );
}
