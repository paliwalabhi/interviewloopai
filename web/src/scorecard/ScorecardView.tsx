// A scorecard as the candidate reads it: the overall level, then each area closed to one line,
// which opens to its evidence. Every quote links to the event it came from.

import { useState } from "react";

import type {
  DimensionScore,
  EvaluatedScorecard,
  HiddenTests,
  QuestionScore,
  Scorecard,
} from "../api/schemas";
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

function hiddenSentence(h: HiddenTests): string | null {
  switch (h.status) {
    case "ran":
      return `Hidden tests: ${String(h.passed)} passed, ${String(h.failed)} failed.`;
    case "load_error":
      return "Your final code did not load, so every hidden test counts as failed.";
    case "timeout":
      return "The hidden tests did not finish in time, so every one counts as failed.";
    case "not_run":
      return "The hidden tests did not run, so no test cap was applied.";
    case "not_used":
      return null;
  }
}

function HiddenTestsLine({ hidden }: { hidden: HiddenTests | null }) {
  const sentence = hidden && hiddenSentence(hidden);
  if (!sentence) return null;
  return (
    <p className="hidden-tests" data-hidden-tests={hidden.status}>
      {sentence}
    </p>
  );
}

/** An older evaluation kept no wording, so it shows what the rubric says now. */
function WordingLine({ scored, shown }: { scored: string | null; shown: string | null }) {
  if (scored === null || shown === null) return null;
  return (
    <p className="other-wording">
      {`This attempt was scored with rubric version ${scored}, whose wording was not saved. ` +
        `The wording here is from version ${shown}.`}
    </p>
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

/** The areas of one rubric, each closed to one line. ``prefix`` keeps the open areas of two
 * questions apart. */
function Areas({
  sessionId,
  dimensions,
  prefix,
  open,
  keep,
}: {
  sessionId: string;
  dimensions: readonly DimensionScore[];
  prefix: string;
  open: ReadonlySet<string>;
  keep: (next: ReadonlySet<string>) => void;
}) {
  const keyOf = (d: DimensionScore): string => `${prefix}${d.id}`;
  const allOpen = dimensions.every((d) => open.has(keyOf(d)));
  return (
    <section className="areas" aria-label={prefix === "" ? "Areas" : `Areas, ${prefix}`}>
      <div className="areas-bar">
        <h3>By area</h3>
        <button
          type="button"
          onClick={() => {
            const next = new Set(open);
            for (const d of dimensions) {
              if (allOpen) next.delete(keyOf(d));
              else next.add(keyOf(d));
            }
            keep(next);
          }}
        >
          {allOpen ? "Close all" : "Open all"}
        </button>
      </div>
      {dimensions.map((d) => (
        <Dimension
          key={d.id}
          sessionId={sessionId}
          d={d}
          open={open.has(keyOf(d))}
          onToggle={(now) => {
            if (now === open.has(keyOf(d))) return;
            const next = new Set(open);
            if (now) next.add(keyOf(d));
            else next.delete(keyOf(d));
            keep(next);
          }}
        />
      ))}
    </section>
  );
}

function Strengths({
  sessionId,
  strengths,
}: {
  sessionId: string;
  strengths: EvaluatedScorecard["unscored_strengths"];
}) {
  if (strengths.length === 0) return null;
  return (
    <section className="strengths" aria-label="Other strengths">
      <h3>Other strengths, not scored</h3>
      <ul>
        {strengths.map((s) => (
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
  );
}

/** One question of a session with several: its own level, areas and strengths. */
function QuestionPart({
  sessionId,
  q,
  open,
  keep,
}: {
  sessionId: string;
  q: QuestionScore;
  open: ReadonlySet<string>;
  keep: (next: ReadonlySet<string>) => void;
}) {
  const name = `Question ${String(q.index + 1)}`;
  return (
    <section
      className="question-score"
      aria-label={`${name}: ${q.title}`}
      data-question={q.index}
      data-level={q.overall.level ?? "none"}
    >
      <h3>
        {name}: {q.title}
      </h3>
      {q.reached ? (
        <>
          <p>
            <span className="level">{levelText(q.overall.level)}</span>{" "}
            <Meter level={q.overall.level} /> {q.overall.areas_reached} of {q.overall.areas} areas
            reached.
          </p>
          <HiddenTestsLine hidden={q.hidden_tests} />
          <WordingLine scored={q.rubric_version} shown={q.wording_from_version} />
          <Areas
            sessionId={sessionId}
            dimensions={q.dimensions}
            prefix={`q${String(q.index)}:`}
            open={open}
            keep={keep}
          />
          <Strengths sessionId={sessionId} strengths={q.unscored_strengths} />
        </>
      ) : (
        <p>Not reached: the interview ended before this question. It counts as level 1 overall.</p>
      )}
    </section>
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
  const several = card.questions.length > 0;
  return (
    <>
      <section className="overall" aria-label="Overall" data-level={card.overall.level ?? "none"}>
        <h3>
          Overall: <span className="level">{levelText(card.overall.level)}</span>
        </h3>
        <Meter level={card.overall.level} />
        {several ? (
          <p>
            Each of the {card.questions.length} questions counts the same. An area you did not
            reach, or a question you did not reach, counts as level 1 here.
          </p>
        ) : (
          <p>
            {card.overall.areas_reached} of {card.overall.areas} areas reached. An area you did not
            reach counts as level 1 here.
          </p>
        )}
        <HiddenTestsLine hidden={card.hidden_tests} />
        <WordingLine scored={card.rubric_version} shown={card.wording_from_version} />
      </section>
      {several ? (
        card.questions.map((q) => (
          <QuestionPart key={q.index} sessionId={sessionId} q={q} open={open} keep={keep} />
        ))
      ) : (
        <>
          <Areas
            sessionId={sessionId}
            dimensions={card.dimensions}
            prefix=""
            open={open}
            keep={keep}
          />
          <Strengths sessionId={sessionId} strengths={card.unscored_strengths} />
        </>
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
