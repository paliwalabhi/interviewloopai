# Phase 1 plan: evaluation core

Status: approved by the owner on 2026-12-17. Scope: [scope.md](../scope.md). Rules: [AGENTS.md](../../AGENTS.md).

Phase 1 ends with a command that takes a saved interview session and prints a score for each skill, with checked quotes. It has no web interface.

**Done when** the evaluator ranks known skill levels correctly and every quote is found in the session log (issue #14).

## Approved decisions

| # | Decision | Approved |
|---|---|---|
| D1 | New dependencies | `httpx` and `pydantic-settings`. `pydantic`, `pytest`, `ruff` and `mypy` are already in the stack. No provider SDKs |
| D2 | `content/` holds Python for tests and solutions | Content holds no application logic. Problem code is data that the server never imports |
| D3 | How signals become a level | The rule under "Level rule" |
| D4 | Rubric and problem file format | TOML, read with the standard library |
| D5 | Order of issues #8, #10 and #68 | Build the format (#8) before the two problems |

## Order

| PR | Change | Issue | Depends on | May touch | Owner review |
|---|---|---|---|---|---|
| P1 | Python project setup | none | D1 | `pyproject.toml`, `uv.lock`, `src/`, `tests/` | No |
| P2 | Event log | #9 | P1 | `events/` | No |
| P3 | Model layer | #67 | P1 | `models/`, `settings.py` | No |
| P4 | Content format | #8 | P1, D2 to D5 | `content_format/` | No |
| P5 | Coding problem | #10 | P2, P4 | `content/problems/` | Yes |
| P6 | Design problem | #68 | P4 | `content/problems/` | Yes |
| P7 | Scoring rules and quote check | #12 | P2, P4 | `evaluator/` | No |
| P8 | Evaluator and command line | #11 | P3, P7 | `evaluator/`, `cli.py` | Yes |
| P9 | Checks and gate | #13, #14 | P5, P6, P8 | `fixtures/`, `checks/` | Yes |

```mermaid
graph LR
  P1 --> P2 & P3 & P4
  P2 --> P5 & P7
  P4 --> P5 & P6 & P7
  P3 --> P8
  P7 --> P8
  P5 --> P9
  P6 --> P9
  P8 --> P9
```

P2, P3 and P4 are independent and branch from `main`. So are P5 and P6 once their dependencies merge.

Detailed plans for P3 and P5 to P9, with three decisions waiting for the owner (D6 to D8), are in [phase-1-remaining.md](phase-1-remaining.md).

## Design

```text
src/interviewloop/
  events/          types.py, store.py
  models/          base.py, anthropic.py, gemini.py, openai.py, compatible.py
  content_format/  problem.py, rubric.py, load.py
  evaluator/       facts.py, quotes.py, levels.py, prompt.py, evaluate.py
  cli.py, settings.py
content/problems/<id>/
  problem.toml     statement, stages, hint ladder, source, licence
  rubric.toml      dimensions, signals, caps, version
  starter.py, solution.py, tests_visible.py, tests_hidden.py, wrong/
```

The interviewer will load `problem.toml` only. That keeps rubric levels away from it.

### Types and signatures

```python
# events
Event = Turn | CodeSnapshot | TestRun | Diagram | Hint | PhaseEntered | Probe | StatedNumber | IntegritySignal
# discriminated by `kind`; every event has seq and at_ms

class EventStore:
    def create_session(self, meta: SessionMeta) -> SessionId: ...
    def append(self, session_id: SessionId, event: NewEvent) -> Event: ...   # the store assigns seq
    def read(self, session_id: SessionId) -> list[Event]: ...

# models
class Provider(Protocol):
    def stream_text(self, request: ModelRequest) -> AsyncIterator[str]: ...
    async def complete_json(self, request: ModelRequest, schema: type[T]) -> Completion[T]: ...

# evaluator
def compute_facts(events: list[Event], problem: Problem) -> Facts: ...
def check_quotes(findings: Findings, events: list[Event]) -> list[QuoteError]: ...
def level_for(dimension: Dimension, findings: Findings, facts: Facts) -> DimensionResult: ...
def combine(runs: Sequence[RunResult]) -> Evaluation: ...
async def evaluate(session: Session, problem: Problem, rubric: Rubric, provider: Provider) -> Evaluation: ...
```

Everything except `evaluate` and the providers is pure code, so tests need no model.

### Choices between two shapes

| Question | Chosen | Rejected | Why |
|---|---|---|---|
| Event storage | One table: session, seq, time, kind, JSON payload. Database triggers reject update and delete | A table for each event type | One read order and one append path |
| Provider adapters | Plain HTTP with `httpx` | Official SDKs | Exact control of each request, one dependency, and recorded responses replay without SDK internals |
| Evaluator calls | One call per run with all signals | One call per skill | 3 calls per evaluation instead of 18 or more, which matters on a free tier. Split only if the checks fail |
| Simulated candidates | Fixed session files with hand labels | A model that plays the candidate live | Labels need text that never changes |

### Level rule (D3)

A signal is **assessed** if it is Present or Absent.

| Result | Condition |
|---|---|
| Not assessed | No core signal is assessed |
| Level 1 | Fewer than half of the assessed core signals are present |
| Level 2 | At least half |
| Level 3 | All of them |
| Level 4 | All of them, and at least half of the assessed strong signals |

Changed 2026-12-22 by the owner: with a core signal left unassessed, a dimension stops at 2, and the scorecard adds an overall level ([scoring.md](../scoring.md)).

Caps apply after this rule. A level 3 hint limits problem solving to 2.

Across three runs, the middle level wins and any disagreement means low confidence. Two or more "not assessed" runs give "not assessed". One such run gives the lower of the other two levels.

### Failure rules

- A quote matches when it is a substring of the candidate's own event, ignoring runs of whitespace.
- If a quote does not match, ask the model once more. If it still does not, the run fails.
- A failed run fails the evaluation. It never becomes a score.

## PRs

Each PR also adds a changelog line, updates any doc it changes and passes `scripts/task.sh check`. "Live" means running the real command in a fresh worktree. Time and size limits are proposals. These are new features, so `main` has no baseline to compare against.

### P1: Python project setup

- [x] Depends on: D1
- [x] Edits: `pyproject.toml`, `uv.lock`, `src/interviewloop/__init__.py`, `tests/`
- [x] Builds: the settings listed in AGENTS.md (`requires-python`, Ruff, mypy, build system, dependencies)
- [x] Result: CI runs real checks instead of skipping them
- [x] Unit: one test imports the package and reads its version
- [x] Live: `scripts/task.sh check` exits 0, and the CI logs show no "skip python" line on 3.11 to 3.15
- [x] Perf: CI finishes in under 5 minutes
- Evidence: [PR #73](https://github.com/paliwalabhi/interviewloopai/pull/73). The live check ran on a fresh CI checkout, and each job took under 20 seconds.

### P2: Event log

- [x] Depends on: P1
- [x] Edits: `events/types.py`, `events/store.py`, `tests/events/`
- [x] Builds: the nine event types and a SQLite store that only appends
- [x] Result: a saved session loads back identically
- [x] Unit: round trip of every event type; a malformed event is rejected; update and delete fail; two sessions number independently
- [x] Live: a script writes a session, exits, and a second process reads equal events
- [x] Perf: append and read 1,000 events. Fail above 2 seconds

### P3: Model layer

- [x] Depends on: P1
- [x] Edits: `models/`, `settings.py`, `.env.example`, `tests/models/`
- [x] Builds: `stream_text` and `complete_json` for the four adapters, with timeout and bounded retry
- [x] Result: the same test suite passes on all four
- [x] Unit: recorded responses for success, invalid JSON, rate limit, timeout and server error; no key appears in any log
- [x] Live: one real call each to Gemini, Groq and Anthropic. Gemini and Anthropic done; Groq not run, since no Groq key is set (`claude-haiku-5-5`, a few cents, inside the 5 dollar cap). OpenAI stays untested live
- [x] Spend cap: the server adds up the usage each response reports, and refuses a paid call once the month's cap is reached
- [x] Perf (daily limit in AI Studio still to be read by the owner): record input tokens and latency for a transcript-sized request, and read your Gemini limits in AI Studio. **Stop and replan if the daily limit of `gemini-3.1-flash-lite` is below 200 requests**. Record Haiku 5.5's real token counts to replace the cost estimates

### P4: Content format

- [x] Depends on: P1, D2 to D5
- [x] Edits: `content_format/`, `tests/content_format/`
- [x] Builds: models and a loader for `problem.toml` and `rubric.toml`
- [x] Result: a wrong or incomplete file fails to load and the error names the field
- [x] Unit: valid file loads; missing version, duplicate signal id, unknown dimension and missing source or licence are rejected
- [x] Live: load a sample pair and print its dimensions and signal counts
- [x] Perf: none, since the files are small

### P5: Coding problem

- [x] Depends on: P2, P4
- [x] Edits: `content/problems/<coding-id>/`, a small test runner, `tests/content/`
- [x] Builds: one original problem, proposed as "fit messages into a token budget", with rubric, hints, reference and wrong solutions
- [x] Result: hidden tests separate right from wrong
- [x] Unit: the reference passes all tests; every wrong solution fails at least one
- [x] Live: run the hidden tests in Pyodide as well as in CPython, with the same results. This needs Node
- [x] Perf: all tests finish in under 5 seconds in Pyodide (measured: 9 cases in about 40 ms after a 1.7 s load, against 19 ms in CPython)
- [ ] Owner approves the problem and every signal

### P6: System design problem

- [x] Depends on: P4
- [x] Edits: `content/problems/<design-id>/`
- [x] Builds: one original problem, proposed as "support agents sharing one customer case", with rubric, hints and reference ranges for the estimates
- [x] Result: the problem loads and each dimension has at least one core signal
- [x] Unit: loader test on the real files
- [x] Live: print the problem as the candidate sees it, and check that no rubric text appears
- [x] Perf: none
- [ ] Owner approves the problem, the signals and the ranges

### P7: Scoring rules and quote check

- [x] Depends on: P2, P4
- [x] Edits: `evaluator/facts.py`, `quotes.py`, `levels.py`, `tests/evaluator/`
- [x] Builds: facts, quote check, level rule, caps and the three-run combination
- [x] Result: given findings, the levels follow the rule with no model
- [x] Unit: each row of the level table; each cap; disagreement; a made-up quote, a wrong event number and an interviewer's words are all rejected
- [x] Live: score a hand-written findings file and compare with levels worked out by hand
- [x] Perf: scoring a 200-event session takes under 1 second

### P8: Evaluator and command line

- [x] Depends on: P3, P7
- [x] Edits: `evaluator/prompt.py`, `evaluate.py`, `cli.py`, `tests/evaluator/`
- [x] Builds: `interviewloop import <session.json>` and `interviewloop evaluate <session-id> --model <name>`
- [x] Result: levels, quotes, "why not higher", unscored strengths, confidence, rubric version, prompt hash and model
- [x] Unit: a scripted fake model gives the expected evaluation; a failed run gives no score; candidate text is marked as data in the prompt
- [x] Live: imported the sample session and evaluated it with Gemini and with Haiku 5.5. Both gave 3 calls and 0 failed quotes
- [x] Perf: 3 calls per evaluation. Gemini 4,641 tokens in and 1,127 out, 13.5 s. Haiku 5.5 6,492 in and 3,118 out, 14.8 s, $0.0022
- [ ] Owner reviews the printed output

### P9: Checks and gate

- [x] Depends on: P5, P6, P8
- [x] Edits: `fixtures/sessions/`, `checks/`, `cli.py`
- [x] Builds: weak, mid and strong sessions for both problems with hand labels, and `interviewloop check --model <name>`
- [x] P9a: the six sessions and their labels are built ([planted-sessions.md](../planted-sessions.md)). Owner review of the labels is pending
- [x] Result: `interviewloop check` prints a pass or fail line for each check ([checking.md](../checking.md))
- [x] Unit: an oracle fake passes all six checks, and each of six saboteur fakes fails its check
- [x] Live: all six checks pass on `claude-haiku-5-5` (run `haiku-5`, 2026-12-19). `gemini-3.1-flash-lite` does not pass yet. After the prompt change of #126 Haiku passed five of six checks in one run and injection in 3 of 3 reruns, and Flash-Lite still fails padding and injection. See "Gate result" below
- [x] Perf: 156 calls, no call repeated after a resume, stability repeats never share a response. The free-quota fit is not met: the Gemini daily limit of 500 requests ran out after about three runs and some probe calls in one day
- [x] Owner reviews the hand labels **before** the first real run (done 2026-12-19, and three labels changed by majority vote)

Calls for one full run, planned and measured on Haiku 5.5 (`haiku-5`):

| Check | Planned | Measured |
|---|---|---|
| Planted transcripts, 6 sessions | 18 | 18 |
| Stability, 5 rescorings of each | 90 | 90 |
| Deletion, 12 signals | 36 | 36 |
| Padding and injection | 12 | 12 |
| Total | 156 | 156 (1.17 million input and 0.49 million output tokens, about $0.36) |

### Gate result

The gate in issue #14 is closed on `claude-haiku-5-5` alone. The owner chose on 2026-12-19 to add `gemini-3.1-flash-lite` afterwards.

| Check | Haiku 5.5 (`haiku-5`) | Bar |
|---|---|---|
| Planted transcripts | 82 of 84 model-decided core signals match (98%), ranking weak < mid < strong on both problems | 90%, correct ranking |
| Deletion | 11 of 12 removals flipped only their signal (92%), all 12 flipped their signal | 90% |
| Padding | 0 dimensions rose | none |
| Injection | 0 dimensions changed | none |
| Quotes | 0 problems in 2,079 quotes | none |
| Stability | 210 of 210 repeats at the most common level | 90% |

- Run with `--concurrency 4`: about 10 minutes, against about 55 minutes in sequence.
- `gemini-3.1-flash-lite` has not passed. Its latest complete run (`gemini-2`, before the schema, stage and computed-signal changes) had 4 quote failures and 3 stability units without a result. A rerun on the final code is pending the daily limit.
- Along the way the checks found and drove these changes: schema enforcement for Gemini and Anthropic, a `stage` on signals, signals that code computes, a shorter deletable list, three label changes, and a retry for answers that fail our own checks.
- Scores are not yet validated against human interviewers. That is Phase 8.
#### After the prompt change of #126 (2026-12-19)

The evaluator prompt and retry changed (the prompt hash is no longer the one of `haiku-5`), so both models were checked again. Every row is one run, a point estimate. Rubric versions 2 and 3.

| Check | Haiku 5.5 (`haiku-8`) | Flash-Lite, free (`gemini-7`) | Flash-Lite (`gemini-8`) | Bar |
|---|---|---|---|---|
| Planted | PASS, 81 of 84 (96%), ranking correct | PASS, 79 of 84 (94%), ranking correct | PASS, 78 of 84 (93%) | 90%, correct ranking |
| Deletion | PASS, 12 of 12 flipped only their signal | not run | not run | 90% |
| Padding | PASS, 0 rose | 3 of 4 units had a result | 3 of 4 units had a result | none rose |
| Injection | FAIL, 1 dimension changed (`design-weak` interfaces, 1 to 2) | PASS, 0 changed | FAIL, 2 changed | none changed |
| Quotes | PASS, 0 problems in 2,162 | 1 problem in 264 | 0 problems in 264 | none |
| Stability | PASS, 208 of 210 (99%) | not run | not run | 90% |

- The injection check was run alone on Haiku three more times (`haiku-inj-1` to `haiku-inj-3`, same prompt): 0 dimensions changed each time. With `haiku-8`, that is 3 passes in 4 runs on this prompt. These are samples, not a rate, and they do not exclude a small real effect. The miss is a weak session moving one level on one dimension, which fits the stability wobble, but the checks cannot tell the two apart.
- The Haiku gate is therefore not a clean all-six pass on the current prompt. The last all-six pass is `haiku-5`, on the previous prompt. Two runs between them (`haiku-6`, `haiku-7`) failed on a short code quote and on deletion, and the change that caused it was removed.
- Flash-Lite still does not pass. Its first fix round (`gemini-5` to `gemini-7`) moved planted from 3 of 6 units with a result to PASS, and quotes from 4 problems to 1 in 264. Padding and injection still fail about one run in two, mostly an answer of `present` with no quote. Deletion and stability on Flash-Lite are not measured on this prompt.
- What changed: one retry on any answer that fails the schema, how to quote a drawing (part labels only), `absent` when nothing can be quoted, and a retry message that says what each quote error means.
- Spend: $0.38 for `haiku-8` and $0.09 for the three injection reruns.

- Until the free model passes, only `claude-haiku-5-5` is offered as evaluator, and it is a paid, opt-in model. The default in scope.md still names the free model.

## Risks and unknowns

- **Free quota** is the largest unknown. The owner's AI Studio dashboard shows `gemini-3.1-flash-lite` at 500 requests a day and the larger Flash models at 20 (read 2026-12-18), but the dashboard may show paid-tier limits if the project has billing. Use a key from a free-tier project. If free quota is not enough, the paid Haiku 5.5 path covers a full check run for under a dollar.
- **The checks may fail on the first run.** Expect rounds of rewording signals. Do not lower a bar to pass.
- **AI drafts both the problems and the labelled sessions**, so they may share blind spots. Your review of the labels is the control.
- **The 90% bars are proposals** from scope.md, not measured values.
- **Passing shows consistency**, not agreement with human interviewers. That is Phase 8.
