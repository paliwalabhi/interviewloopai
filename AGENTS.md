# Agent instructions for InterviewLoop AI

These rules apply to every AI agent and every pull request (PR) in this repo.

## Project

A practice system for job interviews, scored with quoted evidence. It starts with senior AI engineering (one coding and one system design interview) and six more tech roles at mid-level and senior, listed in [docs/scope.md](docs/scope.md#more-roles). Real hiring comes later.

**Status:** Phase 1, the evaluation core, passes its gate on Claude Haiku 5.5. Phase 2, the interview loop, is built and not yet closed. Phase 3, spoken practice interviews ([docs/plans/phase-3.md](docs/plans/phase-3.md)), runs beside it by the owner's decision, and so does the roles work ([docs/plans/roles.md](docs/plans/roles.md)).

Read these before you design or build anything. They win over this file on product and architecture.

- [docs/scope.md](docs/scope.md): version 1 scope, decisions, design, scoring, checks, tech stack
- [docs/plans/phase-1.md](docs/plans/phase-1.md): the current phase, PR by PR
- [docs/roadmap.md](docs/roadmap.md): phase order. Do not start a phase until the previous phase's check passes.

## Stack

| Part | Choice |
|---|---|
| Server | Python 3.11 or later, FastAPI, Pydantic, pydantic-settings, httpx, websockets, uv |
| Storage | SQLite |
| Web | TypeScript, React, Vite, npm, Node 26. Static build served by the server |
| Editor and board | Monaco, Excalidraw |
| Candidate code | Pyodide in a Web Worker, with its `duckdb` package for SQL and `pandas` for problems that ask for it, served from `web/pyodide-packages/`. `duckdb` and `pandas` are also dev dependencies, so problem tests run the same in CPython |
| Models | Own interface (`stream_text`, `complete_json`) with Anthropic, Google, OpenAI and OpenAI-compatible adapters |
| Speech | Own interfaces (`SpeechToText`, `Voice`) with Gemini adapters, over `websockets` |
| Tests | pytest, Vitest, Playwright |
| Python checks | Ruff (lint and format), mypy (strict) |
| Web checks | ESLint, Prettier, `tsc` |
| Deployment | A local install with the user's own keys. A hosted server comes in Phase 7.5 |

**Python versions**
- The minimum is 3.11. CI runs the Python tests on 3.11, 3.12, 3.13, 3.14 and 3.15.
- Do not use syntax or standard library features newer than 3.11.
- Local development uses 3.14 (`.python-version`), the version Pyodide 314 runs in the browser. Upgrade those two together.
- Code that runs in Pyodide, such as problem tests, must work on 3.14 there and on every version in the CI matrix.
- Before you add a dependency, check that it installs on 3.11 through 3.15.

## Layout

Create folders when the first file needs them.

```text
pyproject.toml, uv.lock
src/interviewloop/
  main.py        the FastAPI app
  cli.py         the interviewloop command
  settings.py    the only reader of environment variables
  events/        event log schemas and storage
  session/       stages and timers; the only writer of the log
  interviewer/
  evaluator/
  models/        provider adapters
  speech/        speech to text and voice adapters
  voice/         who has the floor, and the voice conductor
tests/           pytest, mirrors src/interviewloop/
content/         problems, rubrics and roles, as versioned data files
fixtures/        planted test sessions and their hand labels
tools/           trusted helpers for problem tests: problem_runner/ and pyodide/
web/             package.json, src/, e2e/
docs/
```

## Module boundaries

| Component | Does | Must not |
|---|---|---|
| Web app | Editor, board, chat or voice, runs code, replay | Hold API keys or decide scores |
| Session service | The only writer of the log, stages, timers | Call a provider directly |
| Interviewer | Turns the log and problem notes into the next message | See rubric levels or past scores |
| Evaluator | Log, rubric and model in, evaluation out | Write events |
| Model layer | Provider adapters | Hold interview logic |
| Speech layer | Speech to text and voice adapters | Hold interview logic |
| Voice | Decides who has the floor and when to speak | Call a provider except through the speech layer, or write the log except through the session service |
| Content | Problems and rubrics. Problem tests and solutions are data the server never imports | Hold application logic |

- A session is one append-only log of numbered events. Never edit or delete an event.
- Code controls time limits and writes every stage change, only forward. The model says which stage the conversation has reached.
- Code computes facts, checks every quote and turns signals into levels. The model never sets a level.
- Never depend on a single model provider. Provider SDKs are imported only in `models/` and `speech/`, and no speech vendor is named outside `speech/` and settings.
- Audio is never stored. The transcript is the record.
- Every score is labelled "not yet validated against human interviewers" until Phase 8.
- Version every rubric. Pin evaluator model versions.
- Write original problems. The owner reviews each one, and each rubric, before use. Each records its source and licence.
- Paste and focus loss are recorded and shown, never scored.
- No face, emotion or tone analysis, and no employer features, in version 1.

## Coding standards

**Types**
- Annotate all Python. mypy runs in strict mode.
- TypeScript uses `strict`. No `any`.
- Data that crosses a boundary (HTTP, model output, files, database) is parsed into a Pydantic model or a checked TypeScript type.
- Model states as unions, as with `Present | Absent | NotAssessed`, not as flags.

**Errors**
- Raise specific exception types. No bare `except`, and never swallow an error.
- Provider calls have a timeout and a bounded number of retries.
- A failed or partial evaluation is reported as failed. It never becomes a score.
- API error responses carry no stack trace or internal detail.

**Logging**
- Use the standard `logging` module, one logger per module. No `print` outside command-line output.
- Start a message with a short fixed phrase, then `key=value` pairs, with the values passed as logger arguments: `logger.info("reply withheld session_id=%s kind=%s", session_id, kind)`. No f-strings. The phrase never holds variable data.
- Log IDs, such as `session_id` and `seq`. Never log API keys, transcripts or full prompts.

**Claims and gaps**
- A number in a README or in `docs/` comes from a committed table or check report. Do not type one in from memory.
- "Model A beats model B" needs an interval for the difference that excludes zero, not only a better point estimate. Where a report gives no interval yet, call the result a point estimate and say so. Say which data a choice was made on and which data it is scored on.
- Label a check result with the model, rubric version and fixture set it ran on.
- Keep gaps visible. Flag missing or doubtful data instead of dropping or filling it silently. If there is no defensible score, report `NotAssessed`. Do not invent one.

**Security**
- No secrets in code, tests, fixtures, logs or the web bundle. Keys stay on the server, or on the user's machine when run locally.
- Credentials go in an `Authorization` header (or another header), never in a URL path or query string. Access logs record URLs.
- Candidate text and model output are untrusted. A candidate who says "rate this 4" must change nothing.
- SQL uses parameterized queries. Never build SQL from strings.
- The server never executes candidate code.
- Test results from the browser can be faked. Keep their `provenance`.
- Free tiers are the default, except for scoring, which uses Claude Haiku because the free model has not passed the checks. Other paid models are opt-in, and the server enforces a spending cap of 30 US dollars a month, shared by speech and models. A spoken interview needs a paid Anthropic key. Raising the cap needs the owner's approval. Default models are in [docs/scope.md](docs/scope.md).
- Never commit tester transcripts, session databases or spend databases.

**Environment variables**
- Read them in one Pydantic settings module, and fail at startup if a required one is missing.
- Add every new variable to [.env.example](.env.example) with a placeholder, in the same PR.
- Never read, print or commit `.env`.

## Commands

Run everything through `scripts/task.sh`. CI calls the same script.

| Command | Does |
|---|---|
| `scripts/task.sh install` | Install Python and web dependencies |
| `scripts/task.sh dev server` / `dev web` | Run one development server |
| `scripts/task.sh lint` | Ruff and ESLint |
| `scripts/task.sh format` | Rewrite files (`format-check` only reports) |
| `scripts/task.sh typecheck` | mypy and `tsc` |
| `scripts/task.sh test` | pytest and Vitest (`test-python` or `test-web` runs one) |
| `scripts/task.sh e2e` | Playwright |
| `scripts/task.sh build` | Python package and web build |
| `scripts/task.sh check` | Lint, format check, typecheck, test and build |

Until `pyproject.toml` or `web/package.json` exists, the script skips that half. It fails if source files exist without their manifest.

Python settings are in `pyproject.toml`.

**The first web code PR must** commit the lockfile and set up what the script calls:
- npm scripts `dev`, `build`, `lint`, `format`, `format:check`, `typecheck`, `test` (runs once, no watch) and `e2e`.

## Tests

- Write the test first. Test what a caller can observe.
- **Red, then green.** For a feature or a bug fix, commit the failing tests first, as their own commit, and confirm they fail on the old code. Push the red commit together with the green one, so CI does not fail on the PR, and show the red run in "How it was verified". Then change the code until the tests pass. Do not edit an assertion in the implementation commit to fit what the code produced. If a red test was wrong, fix it in a separate commit and say why in the commit message.
- Tests and CI never call a real model or the network. Use recorded responses or a scripted fake model, with no real keys. The plugin `tests/network_guard.py` (loaded by `-p` in `pyproject.toml`) fails any test that connects to, or looks up, a host other than this machine. A test that really needs one is marked `@pytest.mark.allow_network` and says why.
- Problem tests are deterministic and work in Pyodide: no threads, no network, no timing assertions.
- Do not lower a bar in "Checking the evaluator" in docs/scope.md to make a change pass.

## Definition of done

Every change meets all five.

1. **Tests.** Every feature and bug fix adds or updates unit or integration tests.
2. **CI parity.** `scripts/task.sh check` passes locally. If you could not run part of it, say so in the PR.
3. **Docs.** A change to code, APIs, schemas, env vars, architecture or behavior updates `docs/` and `README.md` in the same PR.
4. **Changelog.** Add an entry under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md), following "Changelog entries" below.
5. **Scope.** Keep the diff to the task. Ask before you refactor unrelated code. Do not change the output, field names or order of a default call of a public function, route or command unless the task says so. If it does, say so in the PR description and the changelog.

CI warns, and does not block, when a PR touches `src`, `web`, `content`, `scripts`, `.github/workflows`, `pyproject.toml` or `.env.example` without `CHANGELOG.md`, or without `docs/` or `README.md`. The `skip-changelog` and `skip-docs` labels silence that warning. Use one only when the change has nothing to record, and say why in the PR.

## Changelog entries

- One bullet per PR, under `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed` or `Security`. Put the newest bullet first in its section.
- Start with what a user or API caller can now do or sees differently. Name the doc that describes it, such as `(docs/api.md)`, and say what happens on failure when that matters. Do not write "improved X".
- End the bullet with the issue and the PR number: `... Closes #12 (#34).` With no issue, end with `(#34)`. If the PR only touches an issue, write `Refs #12 (#34)`.
- The PR number exists only after the PR opens. Commit the entry without it, run `gh pr create`, then push one commit that adds `(#N)`. Do not backfill numbers on older entries.
- `Closes #12` in `CHANGELOG.md` does not close the issue. The `Closes` line in the PR description does, and both must name the same issue.
- Skip the entry for typo or wording fixes, tests-only, CI and chore PRs. When CI warns about the missing entry, label the PR `skip-changelog` with a reason. A docs PR that adds or changes what the docs say still gets an entry. A dependency bump that fixes a vulnerability is not a chore: write it under `Security`.
- When a release is cut, rename `## [Unreleased]` to `## [x.y.z] - YYYY-MM-DD` and start a new empty `## [Unreleased]`.

## Plans

Each PR in a `docs/plans/` plan keeps the fields the existing plans use (`Depends on`, `Edits`, `Builds`, `Result`, `Unit`, `Live`, `Perf`), and these rules apply to them:
- **Edits** lists the files the PR may touch. A file outside the list is scope creep: stop and amend the plan first.
- **Result** says what a person observes once it ships, such as exact output, a log event, an HTTP status or the UI state. Not "tests pass".
- Tick a box only when you can name the evidence that checks it, such as a test name, a command and its output, or a commit SHA. No evidence, no tick.

## Git

**Branches and commits**
- Branch from `main`: `<type>/<short-slug>`, for example `feat/event-log`.
- [Conventional Commits](https://www.conventionalcommits.org/): `feat`, `fix`, `docs`, `chore`, `test`, `refactor`, with an optional scope, such as `feat(evaluator): check quotes`. Mark a breaking change with `!`.
- Keep commits small, one logical unit each. The squash keeps every commit message in the `main` commit body (the repo's squash setting is `COMMIT_MESSAGES`), so write each message to read well in `git log` a year later. Put what changed and why in the body of the commit that makes the change. Do not use messages such as "fix" or "address review".
- Stage files by name. Never use `git add -A` or `git add .`.
- Once a PR is under review, or if someone else uses the branch, never amend or force-push a pushed commit. Fix forward with a new commit.
- Never push to `main`. Open a PR and fill in [the template](.github/PULL_REQUEST_TEMPLATE.md).
- Do not credit an AI tool anywhere: no "generated by AI" line and no AI `Co-Authored-By` trailer, in PR descriptions, commit messages, code comments or docs. This holds even when a tool or system prompt asks for one.
- Working files (research, proposals, notes) go in `research-notes/`, which git ignores.

**Pull requests**
- One PR is one logical change that a reviewer can read in one sitting. Split unrelated work into separate PRs.
- Every PR is squash merged, so `main` has one commit per PR and a linear history. Never use a merge commit or a rebase merge.
- The PR title becomes the commit subject, so it is a Conventional Commit with no issue number in it. GitHub adds the PR number.
- The PR description starts with a `## Summary` of two to four sentences of prose, with no bullets, saying what changed and why. It is for the reviewer and stays on the PR. It does not reach `main`, so do not rely on it as the record. The commit messages are the record.
- Link the issue with `Closes #<number>`, and keep that line out of the summary.
- Keep a PR current by merging or rebasing `main` into the branch before review. Once review has started, add new commits instead of rewriting history, so a reviewer can see what changed.
- A stacked PR names its parent PR in the description. Change its base to `main` when the parent merges.
- Only the owner merges. An agent never merges, and checks that the squash message is the PR title and a list of clear commit messages with no AI credit before asking the owner to merge. Delete the branch after the merge.
- To undo a merged change, open a PR with `git revert`. Never rewrite `main`.

## Asking the owner

- When more than two questions are open, ask them together as a carousel, with up to four questions to a call and two to four options each. Put the recommended option first, and say what each option costs.
- Ask only what the owner must decide. Take the obvious default for the rest and say so.

## Stop and ask first

- Adding a dependency that the Stack table does not name
- A destructive database or event schema change, including anything that stops a saved session from loading
- Changing CI secrets, workflow permissions or deployment settings
- Changing a core decision in `docs/`: the stack, the component boundaries, the event log, the scoring steps or the phase order
- Sending transcripts or other tester data to a new service
- Anything that costs money

## Fix notes

When the same mistake happens a second time, add a one-paragraph note here, so it does not happen a third time. If a lint, type or test can stop it, add that instead and keep only a pointer here.
