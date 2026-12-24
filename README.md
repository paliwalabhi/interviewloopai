# InterviewLoop AI

A system for simulating tech interviews, with the long-term goal of supporting real hiring interviews.

## Try it

On Linux or macOS, with Git, [uv](https://docs.astral.sh/uv/) and Node 26 with npm:

```sh
git clone https://github.com/paliwalabhi/interviewloopai.git
cd interviewloopai
uv sync
npm --prefix web ci
npm --prefix web run build
cp .env.example .env
```

Put a Gemini key and an Anthropic key in `.env`, then run `uv run interviewloop doctor`. It says which key is missing or refused and whether the web app is built, and never prints a key. When it says "Ready", run `uv run interviewloop serve` and open http://127.0.0.1:8000 in Chrome or Edge. Use headphones for a spoken interview.

[docs/install.md](docs/install.md) has the full steps: how to get each key, what it costs, the notice about Gemini's free tier (Google may use what you say and type, and people may read or hear it), and how to send the owner your feedback in one file.

## Status

Phase 1 built the evaluator. Phase 2, not yet closed, built typed coding and design interviews in the browser and their scorecards. Phase 3 adds spoken interviews, session history, feedback and the local install ([plan](docs/plans/phase-3.md)). See the [version 1 scope](docs/scope.md) and the [roadmap](docs/roadmap.md). The evaluator passes all six checks on Claude Haiku 5.5. The free Gemini model has not passed yet.

## Development

Rules for contributors and AI agents are in [AGENTS.md](AGENTS.md). Changes are recorded in the [changelog](CHANGELOG.md).

Project commands run through `scripts/task.sh`, for example `scripts/task.sh check`. Run `scripts/task.sh install` first. It skips the web checks until there is web code. The server supports Python 3.11 or later, and CI tests 3.11 to 3.15. CI looks at the files a pull request changes (`scripts/ci-changes.sh`): a change to docs, the changelog or other Markdown files skips the lint, type, test and build steps, and a change under `web/` or under `src/` and `tests/` runs only its own tests. `docs/api.md` counts as code, because a test checks it against the server. The jobs still report, so the required checks pass. A pull request whose merged tree and job set already passed in an earlier run, such as a stacked pull request after its parent is squash merged and it is rebased, skips its jobs and reports green; a push to `main` always runs everything. To try an interview, run `scripts/task.sh build`, then `uv run interviewloop serve` and open http://127.0.0.1:8000, or sit one in the terminal with `uv run interviewloop mock <problem-id> --model <provider:model>` (`docs/cli.md`). To check a problem and its rubrics against the content rules, run `uv run interviewloop review content/problems/<id>`. `--critic <provider:model>` also has a model read them, `--revise --writer <provider:model>` has a second model fix a copy (`docs/content-review.md`), and `--generate` writes planted sessions for a case or behavioural rubric, labelled blind by other models (`docs/planted-sessions.md`). Developing needs [uv](https://docs.astral.sh/uv/), Node 26 with npm, and Git.

## Licence

[MIT](LICENSE).

## Planning setup

Planning uses the [BMad Method](https://github.com/bmad-code-org/BMAD-METHOD) plugins for Claude Code, declared in `.claude/settings.json`. It needs [uv](https://docs.astral.sh/uv/) and Git. In a Claude Code chat opened in this folder, run `bmad setup`.
