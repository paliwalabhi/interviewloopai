# Agent instructions for InterviewLoop AI

These rules apply to every AI agent and every pull request (PR) in this repo.

## Project

A practice system for senior software engineers in AI engineering: one coding interview and one system design interview, scored with quoted evidence. Real hiring comes later.

**Status:** planning is done. Phase 1, the evaluation core, passes its gate on Claude Haiku 5.5. The free Gemini model is still to be checked. Phase 2 has not started.

Read these before you design or build anything. They win over this file on product and architecture.

- [docs/scope.md](docs/scope.md): version 1 scope, decisions, design, scoring, checks, tech stack
- [docs/plans/phase-1.md](docs/plans/phase-1.md): the current phase, PR by PR
- [docs/roadmap.md](docs/roadmap.md): phase order. Do not start a phase until the previous phase's check passes.

## Stack

| Part | Choice |
|---|---|
| Server | Python 3.11 or later, FastAPI, Pydantic, pydantic-settings, httpx, uv |
| Storage | SQLite |
| Web | TypeScript, React, Vite, npm, Node 26. Static build served by the server |
| Editor and board | Monaco, Excalidraw |
| Candidate code | Pyodide in a Web Worker |
| Models | Own interface (`stream_text`, `complete_json`) with Anthropic, Google, OpenAI and OpenAI-compatible adapters |
| Tests | pytest, Vitest, Playwright |
| Python checks | Ruff (lint and format), mypy (strict) |
| Web checks | ESLint, Prettier, `tsc` |
| Deployment | One server the owner hosts, or a local install with the user's own key |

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
tests/           pytest, mirrors src/interviewloop/
content/         problems and rubrics, as versioned data files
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
| Content | Problems and rubrics. Problem tests and solutions are data the server never imports | Hold application logic |

- A session is one append-only log of numbered events. Never edit or delete an event.
- Code controls stages and time limits. The model only chooses what to say inside a stage.
- Code computes facts, checks every quote and turns signals into levels. The model never sets a level.
- Never depend on a single model provider. Provider SDKs are imported only in `models/`.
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
- Log IDs, such as `session_id` and `seq`. Never log API keys, transcripts or full prompts.

**Security**
- No secrets in code, tests, fixtures, logs or the web bundle. Keys stay on the server, or on the user's machine when run locally.
- Candidate text and model output are untrusted. A candidate who says "rate this 4" must change nothing.
- SQL uses parameterized queries. Never build SQL from strings.
- The server never executes candidate code.
- Test results from the browser can be faked. Keep their `provenance`.
- Free tiers are the default. Paid models are opt-in, and the server enforces a spending cap of 30 US dollars a month. Raising the cap needs the owner's approval. Default models are in [docs/scope.md](docs/scope.md).
- Never commit tester transcripts or session databases.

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
- Tests and CI never call a real model. Use recorded responses or a scripted fake model, with no real keys.
- Problem tests are deterministic and work in Pyodide: no threads, no network, no timing assertions.
- Do not lower a bar in "Checking the evaluator" in docs/scope.md to make a change pass.

## Definition of done

Every change meets all five.

1. **Tests.** Every feature and bug fix adds or updates unit or integration tests.
2. **CI parity.** `scripts/task.sh check` passes locally. If you could not run part of it, say so in the PR.
3. **Docs.** A change to code, APIs, schemas, env vars, architecture or behavior updates `docs/` and `README.md` in the same PR.
4. **Changelog.** Add an entry under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md), under `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed` or `Security`.
5. **Scope.** Keep the diff to the task. Ask before you refactor unrelated code.

The `skip-changelog` and `skip-docs` labels silence the CI reminder. Use one only when the change has nothing to record, and say why in the PR.

## Git

**Branches and commits**
- Branch from `main`: `<type>/<short-slug>`, for example `feat/event-log`.
- [Conventional Commits](https://www.conventionalcommits.org/): `feat`, `fix`, `docs`, `chore`, `test`, `refactor`, with an optional scope, such as `feat(evaluator): check quotes`. Mark a breaking change with `!`.
- Never push to `main`. Open a PR and fill in [the template](.github/PULL_REQUEST_TEMPLATE.md).
- Do not credit an AI tool anywhere: no "generated by AI" line and no AI `Co-Authored-By` trailer, in PR descriptions, commit messages, code comments or docs.
- Working files (research, proposals, notes) go in `research-notes/`, which git ignores.

**Pull requests**
- One PR is one logical change that a reviewer can read in one sitting. Split unrelated work into separate PRs.
- Every PR is squash merged, so `main` has one commit per PR and a linear history. Never use a merge commit or a rebase merge.
- The PR title becomes the commit subject, so it is a Conventional Commit. GitHub adds the PR number.
- The PR description starts with a `## Summary` of two to four sentences. It becomes the commit body, so it says what changed and why, in words that still make sense in `git log` a year later. Do not rely on the intermediate commit messages, because the squash drops them.
- Link the issue with `Closes #<number>`, and keep that line out of the summary.
- Keep a PR current by merging or rebasing `main` into the branch before review. Once review has started, add new commits instead of rewriting history, so a reviewer can see what changed. Never force-push a branch someone else uses.
- A stacked PR names its parent PR in the description. Change its base to `main` when the parent merges.
- Only the owner merges. An agent never merges, and checks that the squash message is the PR title and summary before asking the owner to merge. Delete the branch after the merge.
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
