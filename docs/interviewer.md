# The interviewer

The interviewer turns the session log and the problem notes into the next message. It lives in `src/interviewloop/interviewer/`. It never sees rubric levels, scores or the hint text. It never writes events. The session service does that with what the interviewer yields.

## Interface

`Interviewer` has two methods. Both take a `TurnContext` (session id, problem, events, state, reply mode, elapsed time) and yield parts. In a session with several questions the problem and the events are the open question's only (`docs/session.md`, "Questions").

| Method | When | Yields |
|---|---|---|
| `reply(ctx)` | The candidate has just spoken | `Delta` (streamed mode), and `EnterStage` when the conversation has moved on, before `Said`, `Withheld` or `GiveHint` |
| `nudge(ctx)` | The candidate has been quiet | `OfferHint` when the offer time has passed, else nothing |

`ScriptedInterviewer` replays fixed turns for tests and the API contract. `ModelInterviewer` uses a model provider.

## What the model is told

The system prompt opens with the problem's role, from its `role.toml` (`docs/content-format.md`): "You are {interviewer} interviewing a candidate for {position}." Then come the rules, the same for every role. The record is the log, rendered as `<event>` blocks. Candidate text is data: `<event` inside it is escaped, so it cannot close a block or pose as the interviewer. Only the latest code, the latest drawing and the last two test runs are shown, to keep the prompt small. The drawing is shown as the evaluator sees it: its named parts and the connections between them, with arrow direction (`src/interviewloop/diagram.py`, see `docs/scoring.md`), not only its labels. The brief holds the statement, the problem's facts and the stage goals. It holds no hint text. The candidate is not shown the facts, and the rules tell the interviewer to give one only when the candidate asks about it.

The rules also say that a reply starts with the question, or with the fact the candidate asked for, and never praises, rates or judges an answer. The interviewer adds no requirement, constraint or number that neither the statement nor the facts state. The stage goals name things the candidate may ask about, so the rules also say that the goals are a private plan and that only the candidate's own events show what they asked. When the candidate refers to a question that is not in those events, the interviewer asks them to repeat it. When the candidate's last turn only repeats the interviewer's last question back (`echoes_last_question`: at least 60% of the question's words, at most three new ones, and a question of three words or more), the prompt adds a private note that the question is theirs to answer, so the interviewer does not answer its own question. In a spoken interview (`TurnContext.spoken`) the prompt also asks for two sentences at most, with no lists, headings, code or symbols, because the reply is read aloud.

## Stages

The stages are the interviewer's own plan. It is told never to name one, to suggest the next topic in plain words, and to stay when the candidate says they are not done.

On each candidate turn before the last stage, a second call (`StageCall`) asks which stage that turn belongs to. It runs at the same time as the reply, so the reply does not wait for it. The note about the stage in the reply's prompt can therefore be one turn old. Code takes the answer only if it names a later stage, and records it with every stage passed on the way, so a candidate who asks for a jump, or writes a fake system line, gets `absent` for what was skipped and not `not assessed`. A failed call keeps the stage and the reply still happens.

The clock can also still move a stage (`docs/session.md`).

## Hints

Code writes every hint, word for word from the problem file. The model only decides whether to give one.

- **Asked or stuck.** A candidate who asks for help in the first person ("can I get a hint", "I am stuck", "where do I start"), stays silent for the stuck time, or sees the same test failures three times in a row makes the code ask the model one yes/no question (`HintDecision`). On yes the reply is `GiveHint`. On no the interviewer answers in words. An ordinary question costs no extra call.
- **Offer.** After the offer time with no progress, `nudge` yields `OfferHint`. The session service records the fixed line "Would you like a hint?". The candidate's next turn goes to a second yes/no call (`HintAnswer`). On yes the next hint is given. On no, or a change of subject, the offer closes and nothing is given.
- **Limits.** At most three hints, at least two minutes apart. An offer is not made while one is open, within one offer time of the last, or when the ladder is used up. The offer time is 0 to switch it off. Both times are settings for each interview type (`docs/session.md`).

## The listener

In a spoken interview a silent listener (`interviewer/listener.py`) judges what the candidate is saying, while they say it. It never talks to the candidate and never decides timing, which `voice/` does (V4). It gets the problem statement, the passages said so far with the newest one marked, and the latest code or drawing. It never sees the rubric, a hint or a score. Candidate words are escaped, so they cannot close a block or mark themselves as the newest passage.

One call (`ListenerVerdict`, effort `low`) answers:

| Field | Meaning |
|---|---|
| `assessment` | `on_track`, `detour` (detail the problem does not need now), `misread` (solving a different problem from the one asked), `question_to_you` (asked the interviewer something and waits for the answer, even about a side detail) or `wants_time`. A wrong number or a weak choice is `on_track`, because the interviewer probes those later |
| `finished` | Whether the newest passage ends on a complete point or a question, so a reply is expected now |
| `reason` | A few words |
| `redirect` | For a detour or a misread, one short spoken question that quotes a line of the statement and asks how the work meets it |

Code keeps a redirect only for a detour or a misread, and only if it passes the leak guard below, so it is said aloud only when it leaks nothing. A failed call reads as `on_track` and not finished (`ON_TRACK`), so a broken listener can only make the interviewer wait, never cut in.

The made-up candidates for checking it are in `fixtures/listener/candidates.json`: the seven from the plan, three coding and six more design candidates written before any run, and `finished` labels for 40 passage ends. `uv run python tools/live_checks/listener.py --max-usd 0.50 --runs 3` runs them on Claude Haiku 5.5 and prints, for each candidate, the flag of each passage and where the ladder would ask and cut in. It prints each redirect question for a person to read, and ends with `PASS`, `FAIL` or `INVALID`. A failed call makes a run `INVALID`, because the listener answers "on track" when a call fails. A question asked before the drift starts fails. It needs a real key, so it runs at the hand-back. The script prints the flag of a passage that asks a question (`Q`) but does not score it, and no real model has been run on the wording that puts a question before a detour.

`tools/live_checks/replay.py --max-usd 0.30 --session ID --seq N ...` asks the interviewer again at turns of a saved session and prints the replies for a person to judge. With `--spoken` it also shows each reply's sentence count and flags lists and symbols. Length is not judged, because a longer reply is sometimes needed. `tools/live_checks/reply_speed.py` times a typed design interview, and its result is `INVALID` when a model call failed during the run.

## The leak guard

`LeakGuard` checks every reply before the candidate sees it. A reply is withheld when it holds a run of seven words that appears in:

- the reference solution, a wrong solution, the hidden tests or the problem notes, unless the same run is in text the candidate may see (the statement, the starter code, the visible tests, the stage goals) or in the candidate's own turns. Comments and string literals in the Python files are ignored, because they restate the problem.
- rubric text that is not in the visible problem text (`leaked_strings`).
- hint text the code has not yet given. A hint already given may be repeated.

`checked` mode asks for the reply again once with a note, then withholds. `streamed` mode checks the text so far on each chunk and holds back the last eight words, so a seven-word run is never shown before it is caught. A leak stops the stream. If nothing was shown yet, which is the case when the reply starts by describing the candidate, the reply is asked for again once with the same note as in `checked` mode, and the candidate sees only the second attempt. If text was already shown, or the second attempt leaks too, the stream ends with `Withheld`, and the browser throws away the deltas it showed (`docs/api.md`). A reply that is empty raises `EmptyReply`.

The guard is a word-window check, so it catches copied text, not a paraphrase of the idea. Paraphrase is limited by the prompt and measured in the simulated runs (Q6).

A reply that talks about "the candidate" or about its own instructions is treated like a leak, because the model sometimes writes its reasoning into the reply (seen live on Claude Haiku 5.5). It is asked for again once, then withheld as `narration_leak`.

## Stated numbers

In a design interview, each candidate turn that holds a digit or a number word gets one extra model call (`StatedNumberExtractor`, `interviewer/numbers.py`). The model proposes a label, a value and a unit for each estimate the candidate gave as their own. Code keeps a proposal only if its value is a number the turn writes, in digits (`5`, `18,000`, `2.6 million`, `5k`) or in words (`five thousand`). `session/numbers.py` does that reading. A number the model made up is dropped, the same number twice counts once, and a turn keeps at most eight.

The problem's reference labels (for example "average cases per second") are offered to the model, with no numbers, and a number that fits one is written under exactly that label, because the scorecard facts match on the label. Any other number keeps the model's own label.

`record_stated_numbers` writes a `stated_number` event for each kept number through the session service. A coding interview, a turn with no number, and a failed call all write nothing and never stop the interview. The server wires this in after each candidate turn (Q7b).
