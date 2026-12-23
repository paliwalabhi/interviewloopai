// A scorecard as the candidate reads it: the overall level, then each area closed to one line,
// which opens to its evidence. Every quote links to the event it came from.

import { useState } from "react";

import type { DimensionScore, EvaluatedScorecard, Scorecard } from "../api/schemas";
import { levelText, plural, quoteHref, readOpen, saveOpen } from "./view";

/** A level as four steps. The words beside it say the same, so colour is never the only cue. */
function Meter({ level }: { level: number | null }) {
  return (
    <span className="meter" aria-hidden="true">
      {[1, 2, 3, 4].map((step) => (
        <span key={step} className={level !== null && step <= level ? "step on" : "step"} />
      ))}
    </span>
  );
}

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

function Dimension({
  sessionId,
  d,
  open,
  onToggle,
}: {
  sessionId: string;
  d: DimensionScore;
  open: boolean;
  onToggle: (open: boolean) => void;
}) {
  const present = d.signals.filter((s) => s.answer === "present");
  return (
    <details
      className="dimension"
      aria-label={d.name}
      data-dimension={d.id}
      data-level={d.level ?? "none"}
      open={open || undefined}
      onToggle={(e) => {
        onToggle(e.currentTarget.open);
      }}
    >
      <summary>
        <h3>
          <span className="dimension-name">{d.name}</span>
          <span className="visually-hidden">: </span>
          <span className="level">{levelText(d.level)}</span>
        </h3>
        <Meter level={d.level} />
        {d.level !== null && d.confidence === "low" && (
          <span className="confidence">Low confidence: the three scoring runs disagreed.</span>
        )}
      </summary>
      <div className="dimension-body">
        {d.caps_applied.length + present.length + d.why_not_higher.length === 0 && (
          <p>There is nothing to show for this area.</p>
        )}
        {d.caps_applied.length > 0 && (
          <ul className="caps" aria-label="What held the level down">
            {d.caps_applied.map((cap) => (
              <li key={cap}>{cap}</li>
            ))}
          </ul>
        )}
        {present.length > 0 && (
          <div className="did">
            <h4>What you did</h4>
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
          </div>
        )}
        {d.why_not_higher.length > 0 && (
          <div className="why-not-higher">
            <h4>For a higher level</h4>
            <ul>
              {d.why_not_higher.map((m) => (
                <li key={m.id}>{m.question}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </details>
  );
}

function Evaluated({ sessionId, card }: { sessionId: string; card: EvaluatedScorecard }) {
  const { paste_count: pastes, focus_loss_count: losses } = card.integrity;
  // Which areas are open is kept for this tab, so it is the same after a look at the replay.
  const [open, setOpen] = useState<ReadonlySet<string>>(() => readOpen(sessionId));
  const keep = (next: ReadonlySet<string>): void => {
    saveOpen(sessionId, next);
    setOpen(next);
  };
  const allOpen = card.dimensions.every((d) => open.has(d.id));
  return (
    <>
      <section className="overall" aria-label="Overall" data-level={card.overall.level ?? "none"}>
        <h3>
          Overall: <span className="level">{levelText(card.overall.level)}</span>
        </h3>
        <Meter level={card.overall.level} />
        <p>
          {card.overall.areas_reached} of {card.overall.areas} areas reached. An area you did not
          reach counts as level 1 here.
        </p>
      </section>
      <section className="areas" aria-label="Areas">
        <div className="areas-bar">
          <h3>By area</h3>
          <button
            type="button"
            onClick={() => {
              keep(new Set(allOpen ? [] : card.dimensions.map((d) => d.id)));
            }}
          >
            {allOpen ? "Close all" : "Open all"}
          </button>
        </div>
        {card.dimensions.map((d) => (
          <Dimension
            key={d.id}
            sessionId={sessionId}
            d={d}
            open={open.has(d.id)}
            onToggle={(now) => {
              if (now === open.has(d.id)) return;
              const next = new Set(open);
              if (now) next.add(d.id);
              else next.delete(d.id);
              keep(next);
            }}
          />
        ))}
      </section>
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
