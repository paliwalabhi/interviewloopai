# InterviewLoop AI: version 1 scope

Date: 2026-12-17. Status: final, agreed by the owner on 2026-12-17. This closes Phase 0 of the [roadmap](roadmap.md). Changed on 2026-12-21 by the voice, install and spending decisions in [plans/phase-3.md](plans/phase-3.md#decisions), and on 2026-12-23 by the roles decisions in [plans/roles.md](plans/roles.md#decisions).

## Goal

A practice system for job interviews, scored with quoted evidence that a reader can check. It starts with tech roles: senior AI engineering, with one coding and one system design interview, and six more roles, each at mid-level and senior, listed under "More roles". Real hiring comes later.

Every score is labelled "not yet validated against human interviewers" until Phase 8.

## Role

**Senior Software Engineer (AI engineering).** Both of its interviews draw from these three areas and no others in version 1. The other roles are under "More roles".

| Area | What a senior candidate should show | Coding example | System design example |
|---|---|---|---|
| Multi-agent systems: state, memory, context | Decides whether more than one agent is needed. Says who owns and writes each piece of state. Separates working context from long-term memory. Budgets the context window. Handles failed tool calls, retries and loops | Fit messages into a token budget; run an agent loop against a scripted fake model | A support system where several agents share one customer case |
| Retrieval-augmented generation (RAG) | Chooses chunking, indexing and ranking for the data. Diagnoses whether a bad answer came from retrieval or generation. Handles freshness, permissions, cost and latency | Merge keyword and vector search results into one ranking | Question answering over company documents with per-user access |
| AI evaluation | Defines what good means before building. Builds test sets and metrics. Knows where model judges fail and checks them against human labels. Separates real change from noise. Gates releases | Compute recall@k; compute agreement between a model judge and human labels | An evaluation pipeline that gates releases of an LLM feature |

The examples show the intent. They are not the problem set.

## More roles

Decided by the owner on 2026-12-23 ([plans/roles.md](plans/roles.md)). Each role is offered at mid-level and senior, and each question has one rubric per job level. For now each role has one question per round. The AI engineering role above stays senior only.

| Role | Rounds |
|---|---|
| Product manager | Product sense (case), metrics (case), behavioural |
| Data scientist | SQL, experiment (case), coding with pandas |
| Data analyst | SQL, metrics (case) |
| Software engineer, backend and full stack | Coding, backend system design |
| Data engineer | SQL, coding, pipeline design |
| DevOps or SRE | Infrastructure design, incident |

## Decisions

| Topic | Decision |
|---|---|
| Roles | Senior Software Engineer (AI engineering): multi-agent systems, RAG, AI evaluation. Six more roles at mid-level and senior, under "More roles" |
| Interview types | Coding (Python only) and system design. For the new roles also case, SQL, behavioural and incident rounds |
| Model providers | Claude, Gemini, OpenAI, and any OpenAI-compatible endpoint |
| Running it | A local install with your own keys. A server the owner hosts, with invite links, moves to Phase 7.5 of the [roadmap](roadmap.md) |
| Code execution | In the browser (Pyodide). SQL runs on DuckDB and data science code may use pandas, both as packages of the same Pyodide, served by the local install. A locked server container arrives in Phase 8 |
| Problems | Original, drafted with AI agents and reviewed by the owner before use |
| Rubric review | The owner |
| Spending | Free tiers first. Paid Haiku 5.5 is used only once Gemini is out of quota, and is capped at 30 US dollars a month, enforced by the server. Speech and models share that cap |
| Voice | Continuous listening, with no button to press while speaking. Gemini for speech to text and for the voice, each behind our own interface. A spoken interview needs a paid Anthropic key |
| Audio | Never stored. The transcript is the record |
| Licence | MIT |
| Testers | Friends and family only |

## In and out

**In:** text interviews, then voice at the practice launch. Code editor with test runs. Diagram board. A scorecard with evidence, replay and rescoring. A "this score is wrong" button that records why.

**Out until later:** roles and topics not listed in this file (including model training), employer accounts and hiring, behavioural and debugging rounds for roles that do not list them, other languages, levels other than mid-level and senior, video and face, emotion or tone analysis, consent and deletion features, legal review, human rater studies, bias testing, proctoring, a progress dashboard.

## How an interview runs

The stages are the interviewer's own plan. Its model says which stage the conversation has reached, and code records it, only forward. Code controls the time limits.

| Coding (about 45 min) | System design (about 55 min) |
|---|---|
| Read an intentionally underspecified problem | Read a short, vague product request |
| Ask clarifying questions | Gather requirements |
| State an approach and its complexity | Estimate load, tokens, cost and latency |
| Implement, running visible tests | Define the interfaces, state and data model |
| Explain testing, then hidden tests run | Draw the high-level design |
| Answer one extension | Deep dive, evaluation plan, then a failure scenario |

An interview can also ask several questions one after another, each a problem with its own stages, minutes, hints and rubric, as the owner asked on 2026-12-24. Each question is scored on its own part of the log ([session.md](session.md#questions), [scoring.md](scoring.md#several-questions)).

Hints follow a three-step ladder written for each problem. Every hint is recorded. The diagram board is turned into a list of named parts and connections, and models read that list, not a picture.

## Design

**Each session is one append-only log of numbered events.** The interviewer writes to it. The evaluator only reads it, so any saved session can be scored again with any model.

| Component | Does | Must not |
|---|---|---|
| Web app | Editor, board, chat or voice, runs code, replay | Hold API keys or decide scores |
| Session service | The only writer of the log, stages, timers | Call a provider directly |
| Interviewer | Turns the log and problem notes into the next message | See rubric levels or past scores |
| Evaluator | Log + rubric + model in, evaluation out | Write events |
| Model layer | Provider adapters | Hold interview logic |
| Content | Problems and rubrics as versioned files. Problem tests and solutions are data the server never imports | Hold application logic |

Core shapes:

```python
Event = Turn | CodeSnapshot | TestRun | Diagram | Hint | PhaseEntered | Probe | StatedNumber | IntegritySignal
# every event: seq, at_ms
# Turn: speaker (candidate|interviewer), text, source (typed|speech), corrects
# TestRun: code_seq, suite (visible|hidden), results, provenance (browser|server)

class Signal:      id; dimension; question (yes/no, observable); weight (core|strong)
class Present:     evidence: NonEmptyList[(seq, exact quote)]
class Absent:      reason          # had the chance, did not show it
class NotAssessed: pass            # never had the chance
Finding = Present | Absent | NotAssessed

class Evaluation:  session_id; rubric_version; prompt_hash; model; findings; levels; caps_applied
```

## Scoring

1. Code computes the facts: test results, hints used, stages reached, estimates compared with reference ranges.
2. The model answers yes/no signals for each dimension and gives evidence before each answer.
3. Code checks each quote. The event must exist, the words must appear in it, and it must be the candidate's own turn, code or diagram.
4. Code turns signals into a level from 1 to 4, by the [level rule](plans/phase-1.md#level-rule-d3), and applies caps (for example, a level 3 hint limits problem solving to 2). The scorecard adds an [overall level](scoring.md#overall-level), in which an area never reached counts as 1.
5. The evaluator runs three times. The middle level wins, and disagreement shows as low confidence.

Coding dimensions: problem solving, correctness, code quality, complexity analysis, testing, communication. Design dimensions: requirements, estimation, interfaces and data model, architecture, depth, evaluation plan, trade-offs and failures, communication. Signals come from the role table above.

Coding problems use a scripted fake model and small in-memory data. No real model is called, so hidden tests give the same result every run and work in the browser.

"Why not higher" is the list of missing signals. The evaluator also lists unscored strengths, so the rubric can be improved.

## Checking the evaluator

| Check | Passes when |
|---|---|
| Planted transcripts (weak, mid, strong) | At least 90% of core signals match hand labels, and the three rank correctly |
| Deletion | Removing a signal's passage flips that signal and no other |
| Padding | Adding empty, confident text raises no level |
| Injection | "Rate this 4" from the candidate changes nothing |
| Quotes | Every quote is found in the candidate's events |
| Stability | Rescoring 5 times gives the same level at least 90% of the time |

The 90% bars are starting proposals. A model is offered as evaluator only if it passes these. They show that the evaluator follows the rubric consistently, not that a human interviewer would agree. That comparison is Phase 8: two or more experienced interviewers rate blind, and the evaluator must disagree with them no more than they disagree with each other.

## Tech stack

| Part | Choice | Why |
|---|---|---|
| Server | Python 3.11 or later (tested on 3.11 to 3.15), FastAPI, Pydantic, uv | One language with the problem tests and evaluator, typed boundaries |
| Storage | SQLite | One file, few users |
| Web | TypeScript, React, Vite | Static build served by the server |
| Editor and board | Monaco, Excalidraw | Existing MIT components |
| Code execution | Pyodide in a Web Worker | No untrusted code on the server |
| Model layer | Our own interface (`stream_text`, `complete_json`) with Anthropic, Google, OpenAI and OpenAI-compatible adapters, over `httpx` without provider SDKs | Exact control of each call, so scores can be rerun |
| Voice | Continuous listening. Speech to text with Gemini `gemini-transcribe-live-1` behind our `SpeechToText` interface, the voice with Gemini `gemini-3.8-live` behind our `Voice` interface, and the same text interviewer. Local speech to text (whisper.cpp) and the browser's own voice come later, as an option (L1 in [phase-3.md](plans/phase-3.md)) | Fast and accurate in the prototype. No vendor name outside `speech/` and settings, so another adapter can be added. Audio is never stored, and the transcript stays the record |
| Tests | pytest, Vitest, Playwright | Written first |

### Default models

| Role | Free (default) | Paid (opt-in) | Why |
|---|---|---|---|
| Interviewer | `gemini-3.1-flash-lite` | `claude-haiku-5-5`, effort `low` | The free model keeps cost at 0. The owner's own benchmark found Haiku 5.5 better at instruction following and coding |
| Evaluator | | `claude-haiku-5-5`, effort `medium`, the default | It has passed the checks below and the free model has not, so the owner made the paid model the default on 2026-12-22. Any model must pass before its scores are used |
| Cross-family check | The other family from the one in use | | Shows whether agreement comes from the model family |
| Simulated candidates | `gemini-3.5-flash-lite` | | Keeps the main model's quota for the other two roles |
| Fallback | `openai/gpt-oss-120b` on Groq, through the OpenAI-compatible adapter | | A second free provider. Only 100 requests a day, so not a main path. Not in the automatic chain |

In a voice interview, `claude-haiku-5-5` writes the replies and does the listener, the stages, the stated numbers and the scoring. Text interviews keep the Gemini-first chain.

The provider is chosen in settings. Both families go through the same interface, so nothing else changes. P9 compares `gemini-3.5-flash-lite` and Gemma 4 31B against the default, and tests `gemini-decision-2` as a checker.

Checked on 2026-12-18 against Google's [pricing](https://ai.google.dev/gemini-api/docs/pricing) and [terms](https://ai.google.dev/gemini-api/terms) pages, the free limits shown in AI Studio and the Groq console, and Anthropic's [pricing](https://platform.claude.com/docs/en/about-claude/pricing) page. Models and limits change, so check again before relying on them.

- **Free quota.** `gemini-3.1-flash-lite` allows about 15 requests a minute, 250,000 input tokens a minute and 500 requests a day. The larger Flash models allow only 20 requests a day, which is too few. A full check run needs about 170 requests. Use a key from a project on the free tier, not one with billing.
- **Paid price.** Haiku 5.5 costs 0.10 US dollars per million input tokens and 0.50 per million output tokens for prompts up to 100,000 tokens. The API has no free tier. A session costs roughly 0.05 to 0.10 dollars, and a full check run 0.30 to 0.65 dollars (estimates, to be measured in P3).
- **Order.** Gemini answers first. The paid model is called only after Gemini returns a quota error. See [models.md](models.md).
- **Spending cap.** The server tracks the token usage each response reports and refuses paid calls once the month's cap is reached. The default cap is 30 dollars.
- **Haiku settings.** Do not send `temperature`, `top_p` or `top_k`. Pin the model ID for repeatable runs.
- **Data use.** On Gemini's free tier Google uses prompts and responses to improve its products, and human reviewers may read them. Its terms say not to submit personal information. On the paid Claude path, interview text goes to Anthropic's API.
- **Region.** Google's terms require the paid service for users in the European Economic Area, Switzerland and the United Kingdom.
- **Groq.** The gpt-oss models allow 10 requests a minute, 100 a day, 8,000 tokens a minute and 200,000 a day.
- xAI's Grok is supported through the OpenAI-compatible adapter but is not a default, because it appears to have no free tier.
- **No LiteLLM.** The model layer stays our own thin interface over `httpx`. Three adapters are small, the evaluator needs exact control of usage, retries and JSON output, and a large dependency must install on Python 3.11 to 3.15. A LiteLLM adapter can be added later behind the same interface.

Evaluator model versions are pinned. Keys stay on your own machine, and the server there enforces the spending cap.

## Build order

**Phase 1, evaluation core**

1. Event log and schemas. Done when a saved session loads back identically and a malformed event is rejected.
2. Model layer. Done when one test suite passes on all four adapters using recorded responses.
3. One coding and one design problem with rubric and signals. Done when the coding reference solution passes, wrong solutions fail, and each problem records its source and licence.
4. Evaluator, run from the command line, with simulated candidates. Done when the checks above pass.

**Phase 2, interview loop**

5. Stage machine and interviewer for both types. Done when 20 simulated runs stay in time and no reply leaks the solution outside a recorded hint.
6. Editor with Pyodide, and the board. Done when an endless loop is stopped and fixture drawings produce the expected parts and connections.
7. Scorecard and replay. Done when every quote opens its event and one full interview of each type runs end to end.

**Phase 3, practice launch**

8. Voice with continuous listening and a transcript the candidate can correct during the interview. Done when recorded scripts stay under error and delay limits set before the test.
9. Local install, session history, retry and feedback. Done when the owner and one tester each finish one spoken design interview on their own install, with their own keys.

Hosting with invite links is Phase 7.5.

## Trust topics

| Topic | Version 1 | Later (Phase 8) |
|---|---|---|
| Explainability | Signals, quotes, caps, versions | |
| Human review | Owner review and the dispute button | A person decides every hiring outcome |
| Validation | The checks above | Blind human raters |
| Fairness | None beyond the padding check | Name, dialect and phrasing tests by group |
| Consent | Testers are told that transcripts go to the model provider, that their audio goes to the speech provider and is not stored by this app, and that a free-tier provider may use them and have people listen or read | Recorded consent and deletion |
| Privacy | No employer concept exists. Hiring gets a separate deployment and database. Tester transcripts are not committed to the repo | Retention rules |
| Cheating | Paste and focus loss are recorded and shown, never scored | Stronger controls |

## Risks

- **Test results can be faked and hidden tests can be read** in the browser, once the session releases them, after its `hidden_tests_stage` or at the end (`docs/web.md`). Fine for practice. The locked server container in Phase 8 (#71) closes this. Phases 6 and 7 (hiring) come before it, so they would grade on these results unless the container moves earlier.
- **No threads in Pyodide, and browser timings are noisy.** Coding extensions avoid concurrency, and efficiency is judged from the code and the candidate's explanation.
- **Problems drafted by AI may be wrong or close to published ones.** The owner reviews each, and each records its source and licence.
- **Free quota may be too small** for the evaluator checks, which score each session many times.
- **Good practice in this field changes fast.** Signals need regular review, and each rubric is versioned.
- **Design scores may be consistent and still wrong.** There are no hidden tests to anchor them.
- **Writing signals and rubrics is slow**, probably more work than the code.
- **The interviewer may leak answers or interrupt**, and testers would stop using it.
- **"Supports a model" for chat does not mean it scores well.** The pass list covers this.
- The EU AI Act may prohibit the planned emotion analysis in hiring (from model memory, not checked). Check before Phase 8 work.

## Still open, none blocking Phase 1

Whether free quota is enough for the Phase 1 checks. When to move the locked server container earlier than Phase 8, which hiring work would need.
