# Scoring rules

The code in `interviewloop.evaluator` turns a session log and a model's findings into levels. A session is scored with its problem's rubric for the session's job level (`docs/content-format.md`). No model is called here. The model only answers yes or no per signal, with quotes. Code does the rest.

## Findings

For each signal in the rubric the model returns one of three answers.

| Answer | Meaning | Needs |
|---|---|---|
| `present` | The candidate showed it | At least one `{seq, quote}` |
| `absent` | The candidate had the chance and did not show it | A reason |
| (computed) | Code answered it from the log, for a signal with `computed` set | Same as `present` or `absent` |
| `not_assessed` | The candidate never had the chance | Nothing. Code sets it for any signal whose `stage` the session never reached |

`rubric_mismatches` reports signals that are unknown to the rubric or missing from the findings. A run with either is a failed run.

In a spoken interview the candidate's turns are what speech to text heard. The system prompt tells the model never to judge fluency, accent, grammar or how the candidate speaks, only what they meant, and to quote the words as the event has them, misheard words included.

## Quote check

A quote is valid when all of these hold.

1. The event number exists (`unknown_event` otherwise).
2. The candidate wrote the event: a candidate turn, a code snapshot, or text in a diagram (`not_candidate` otherwise). Interviewer turns and hints are rejected.
3. The quote has at least 10 characters after runs of whitespace are collapsed (`too_short`).
4. It is a case-sensitive substring of that one event's text, after the same collapse (`not_found`). A quote cannot span two events.

Unscored strengths are checked the same way.

The check reads the log through `apply_corrections` (`docs/event-log.md`). A quote from a turn the candidate corrected must match the corrected words, at that turn's `seq`. The correction's own `seq` is not an event a quote can name (`unknown_event`). The scorecard marks such a quote with `corrected` and lists the session's redirect questions under `redirects` (`docs/api.md`). Neither moves a level.

## Drawings

The evaluator does not see a picture or raw Excalidraw JSON. Code turns the scene into a list of parts and connections (`src/interviewloop/diagram.py`, shared with the interviewer), and the prompt shows that list:

```text
Parts:
- "API gateway" (box)
- unlabeled box 1 (box)
Connections:
- "API gateway" -> "Case service" labelled "writes"
- "Orchestrator" -> (loose end)
Groups:
- Group 1 (inside group 2): "Agent A", "Agent B"
Text not on a box:
- "peak is 46 calls a second"
Not read: 2 freehand strokes
```

- A part is a box, diamond, ellipse or image. Its label is the text bound to it. A box with no label is named by its kind and a number. A label used twice is numbered, so a connection says which one.
- An arrow joins the two parts it is bound to. An end bound to nothing, or to a deleted part, is a loose end. The arrow heads give the direction, a line with no head is `--`, and an arrow with heads at both ends is `<->`.
- Groups and frames are listed with the parts in them and the group they are inside.
- Deleted elements are ignored. Freehand strokes are counted, not read.
- A scene that cannot be read gives "The drawing is empty." and never an error.
- Every label is shown word for word, and a quote from a drawing is checked against the text the candidate can see in it (labels, arrow labels, frame names and free text, not deleted elements). The labels of the parts are checked in the order they are listed, so a quote may join them in that order, whatever order they were drawn in.

The interviewer still sees only the labels of the latest drawing.

## Facts

Code computes these from the log. The model never sets them.

- Final code: the last code snapshot. Hidden and visible pass rates come from the latest test run of that suite on the final snapshot. A hidden run whose `outcome` is `load_error` or `timeout` has a rate of 0, as if every hidden test failed, so the cap on a low hidden pass rate applies. If no hidden run on the final code is in the log, the rate is unknown, and an unknown rate triggers no cap. The same holds for a load error saved before runs had an `outcome`: it counted no test, and its rate stays unknown. The scorecard says which of these happened (`hidden_tests`, [api.md](api.md#hiddenran)), as the scoring saw it.
- Hints used and the highest hint level, stages reached, and test runs.
- Paste and focus-loss counts. They are shown and never scored.
- For design problems, each reference range is compared with the latest stated number whose label matches (case ignored): `in_range`, `below`, `above` or `none`.

## Level rule

A signal is assessed if it is `present` or `absent`.

| Result | Condition |
|---|---|
| Not assessed | No core signal is assessed |
| Level 1 | Fewer than half of the assessed core signals are present |
| Level 2 | At least half |
| Level 3 | All of them, and no core signal left unassessed. With one unassessed the level is 2 |
| Level 4 | All of them, and at least half of the assessed strong signals (at least one must be assessed) |

Caps apply after the rule and only lower a level. A cap needs one fact: a hint at or above a level, or a hidden pass rate below a fraction. A cap on a dimension that was not assessed changes nothing. The result lists the caps that lowered the level and the level before caps.

"Why not higher" lists the signals behind the next level, based on the level before caps. For level 1 or 2 it lists the core signals that are not present, absent or not assessed. For level 3 it lists the strong signals that are not present.

## The rubric a scorecard shows

A stored evaluation keeps the names of its dimensions and the questions of its signals, so its scorecard reads the same after the rubric changes. Scoring again uses the installed rubric. An evaluation stored before this copy existed is shown with the installed rubric, and the scorecard says so when the versions differ (`wording_from_version`, [api.md](api.md#scorecard)). Its levels never change.

## Overall level

The scorecard has one level for the whole interview, worked out by code from the dimension levels when it is read: the mean over every dimension, rounded down. A dimension that was not assessed counts as 1, so ending early or running out of time lowers it. It is shown with how many dimensions were assessed. With none assessed there is no overall level. The dimension itself still reads "not assessed".

## Several questions

A session that asks several questions is scored one question at a time, each on its own slice of the log (`docs/session.md`, "Questions") with its own rubric, by the same steps as above. A question the interview ended before is not scored, and no model is asked about it. If any question's evaluation fails, the whole evaluation is failed and holds no score, with each reason naming the question.

The scorecard shows each question with its own levels and its own overall level. The interview's overall level is each question's mean over its dimensions (a dimension not assessed counts as 1), then the mean over the questions, rounded down, so each question weighs the same whatever its number of dimensions. A question never reached counts as 1. With no dimension assessed in any question there is no overall level.

## Three runs

The evaluator runs three times. The middle level wins. Two or more not-assessed runs give not assessed. One not-assessed run gives the lower of the other two. Any difference between runs means low confidence.

## Try it without a model

```text
python -m interviewloop.evaluator.score SESSION FINDINGS [FINDINGS FINDINGS] PROBLEM_FOLDER
```

It scores with the rubric of the session's job level (`meta.job_level`, senior when the file has none), and exits 1 if the problem has no rubric for that level. It prints each dimension's level, the checked quotes result and the facts. It exits 1 if a quote fails or a signal is missing. A session file is JSON with `meta` and `events` (the store numbers events from 1 in order). A sample is in `tests/evaluator/fixtures/`.
