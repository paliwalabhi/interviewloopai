# InterviewLoop AI

A system for simulating tech interviews, with the long-term goal of supporting real hiring interviews.

Status: planning. See the [version 1 scope](docs/scope.md) (final) the [roadmap](docs/roadmap.md) and the proposed [Phase 1 plan](docs/plans/phase-1.md). Phase 1 has started: the Python project setup, the [event log](docs/event-log.md), the [content format](docs/content-format.md) and the [scoring rules](docs/scoring.md), the [model layer](docs/models.md), the [evaluator command line](docs/cli.md), the [evaluator checks](docs/checking.md), the [session state and service](docs/session.md) and the [HTTP API contract](docs/api.md) (Phase 2 has started), the first coding and design problems and six planted test sessions are in. The Phase 1 gate is closed on Claude Haiku 5.5, which passes all six evaluator checks. The free Gemini model has not passed yet. There is no user-facing feature yet.

## Development

Rules for contributors and AI agents are in [AGENTS.md](AGENTS.md). Changes are recorded in the [changelog](CHANGELOG.md).

Project commands run through `scripts/task.sh`, for example `scripts/task.sh check`. Run `scripts/task.sh install` first. It skips the web checks until there is web code. The server supports Python 3.11 or later, and CI tests 3.11 to 3.15. CI looks at the files a pull request changes (`scripts/ci-changes.sh`): a change to docs, the changelog or other Markdown files skips the lint, type, test and build steps, and a change under `web/` or under `src/` and `tests/` runs only its own tests. `docs/api.md` counts as code, because a test checks it against the server. The jobs still report, so the required checks pass. To try an interview, run `scripts/task.sh build`, then `uv run interviewloop serve` and open http://127.0.0.1:8000, or sit one in the terminal with `uv run interviewloop mock <problem-id> --model <provider:model>` (`docs/cli.md`). Developing needs [uv](https://docs.astral.sh/uv/), Node 26 with npm, and Git.

## Licence

[MIT](LICENSE).

## Planning setup

Planning uses the [BMad Method](https://github.com/bmad-code-org/BMAD-METHOD) plugins for Claude Code, declared in `.claude/settings.json`. It needs [uv](https://docs.astral.sh/uv/) and Git. In a Claude Code chat opened in this folder, run `bmad setup`.
