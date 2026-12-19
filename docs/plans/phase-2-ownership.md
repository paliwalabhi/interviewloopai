# Phase 2 ownership: server side and web side

Two agents build [Phase 2](phase-2.md). This page says who builds what, in what order, and how they hand work to each other. It is the one place for this, so the two sides read the same rules. The plan says what each PR builds. This page says who builds it.

| Side | Who | Works in | Owns |
|---|---|---|---|
| Server | Claude Code, in the repo checkout | Python | `src/`, `tests/` (Python), `content/`, `fixtures/`, `docs/` except the web docs, `pyproject.toml`, `uv.lock`, `settings.py`, `.env.example`, `docs/api.md` |
| Web | Claude Duet | TypeScript | `web/`, `docs/web.md`, the CI web job in `.github/workflows/ci.yml`, `web/package-lock.json` |

The owner reviews and merges every PR. Neither agent merges.

## Who builds which PR

The last column says what must exist before a PR can start. A PR that needs an unmerged PR from the same side is built on that PR's branch, see Stacked PRs.

Status as of 2026-12-19. "Done" means merged to `main`.

| PR | Change | Side | Status | Needs before it can start |
|---|---|---|---|---|
| Q1 | Stage clock and session state | Server | Done (#95) | |
| Q2 | Session service | Server | Done (#95) | |
| Q7a | HTTP API contract | Server | Done (#96) | |
| Q3 | Interviewer, hint offers, solution-leak guard | Server | Next | Q2 (done) |
| Q4 | Stated numbers | Server | Next | Q2 |
| Q5 | Terminal mock interview | Server | | Q3, Q4 |
| Q7c | Starter code and visible tests in the API | Server | Next | Q7a (done). Web Q9 and Q10 wait on it |
| Q7b | Real interviewer in the API, `interviewloop serve` | Server | | Q7a, Q3, Q4 |
| Q12a | Diagram parts and connections | Server | | Q2 |
| Q13a | Evaluation job, stored evaluations, scorecard routes | Server | | Q7b |
| Q6 | Simulated runs, leak and injection tests | Server | | Q3, Q4 |
| Q15b | Gate report, close of Phase 2 | Server | | Q15a |
| Q8 | Web shell | Web | Next | Q7a |
| Q9 | Code editor with edit history | Web | | Q8, Q7c |
| Q10 | Visible tests in Pyodide | Web | | Q9, Q7c |
| Q11 | Hidden tests after the test stage | Web, with a small server part | | Q10 |
| Q12b | Diagram board | Web | | Q8, Q12a |
| Q13b | Scorecard page | Web | | Q13a, Q8 |
| Q14 | Session replay | Web | | Q13b |
| Q15a | Gate tests (Playwright) | Web | | Q6, Q11, Q12b, Q14 |

## Order of work

**Server.** Q7c, Q3, Q4, Q5, Q7b, Q12a, Q13a, Q6, Q15b. Q7c goes first because it is small and Q9 waits on it. The rest of the order has two reasons. Q5 comes early so the owner can sit a first mock in the terminal and judge the interviewer's questions. Q7b, Q12a and Q13a come before Q6 because the web side waits on them.

**Web.** Q8, Q9, Q10, Q11, Q12b, Q13b, Q14, Q15a. Q8 needs nothing more from the server side. Q9 and Q10 need Q7c, which adds `starter_code` to the problem and a route for the visible tests. Q12b waits for Q12a, and Q13b waits for Q13a, so the server side finishes those first.

**Handoffs.**

| The web side waits for | Built by | What it gets |
|---|---|---|
| The contract | Q7a, done | [api.md](../api.md) |
| Starter code and visible tests | Q7c | `ProblemOut.starter_code` and `GET /api/sessions/{id}/visible-tests`. Q9 and Q10 use them |
| A real interviewer behind the routes | Q7b | The same routes, with real replies. The web side does not need it to build Q8 to Q11, because the scripted interviewer answers |
| Diagram parts | Q12a | A function that turns a saved scene into parts and connections, so Q12b can check its output |
| Scorecard routes | Q13a | The evaluation, the dispute and the rescore routes, written into `docs/api.md` |

The server side waits for the web side only at Q15b, which needs the Q15a tests to pass.

## Stacked PRs

The owner's review and merge is the slowest step, so neither side waits for a merge to start the next PR. When a PR needs the one before it, it is built on top of that PR's branch, as AGENTS.md allows.

**How**
- Branch from the parent's branch, not from `main`. Open the PR with the parent's branch as its base. The first line of the description says `Stacked on #<parent>`, so the diff shows only the child's own change.
- A PR that does not need the previous one branches from `main`, as before.
- The owner merges from the bottom of the stack up. The repository deletes a branch on merge, so GitHub moves the child's base to `main` by itself. If it does not, change it with `gh pr edit --base main`.
- After a parent merges, the child merges `main` into its branch. It does not rebase and does not force-push. The parent was squashed, so the merge is clean except for `CHANGELOG.md` and the plan's boxes, where both lines stay.
- If the parent changes while it is under review, the child merges the parent's branch into its own, then runs its checks again. The Live and Perf boxes of a child are measured with its parent in place, and measured again if the parent changed.
- CI runs on a PR whatever its base.

**Limits**
- A stack is at most three PRs deep. The fourth waits until the bottom one has merged.
- A stack stays on one side. A PR that needs a PR from the other side waits for it to merge. A PR that needs two unmerged PRs waits until one has merged.
- Every PR in a stack is a whole change that passes `scripts/task.sh check` on its own.
- If the owner asks for a big change to a parent, the children that sit on it may need rework. Stacking accepts that risk to keep both sides moving.

**The stacks**

| Side | Stack | Why |
|---|---|---|
| Server | Q3, then Q4 on Q3, then Q5 and Q7b each on Q4 | Q5 and Q7b need both Q3 and Q4. Q6 also goes on Q4 |
| Server | Q13a on Q7b once Q3 has merged | Q7b is already three deep with Q3 and Q4 below it |
| Server | Q12a on `main` | It needs only Q2 |
| Web | Q8, then Q9 on Q8, then Q10 on Q9 | Each is built on the one before |
| Web | Q11 on Q10 once Q8 has merged | A fourth level would be too deep |

## The contract

[docs/api.md](../api.md) is the only agreement between the two sides, and a test keeps it in step with the code.
- The web side builds only what the page says. If it needs a route, a field or a code that is not there, it stops and tells the owner. It does not edit Python, `docs/api.md` or the settings.
- The server side changes the page first, in its own PR, and the web side uses it after that PR merges. A change that breaks the web side is called out in the PR description.
- Both sides test against the page, not against each other's code. The web side's tests use a fake server that follows the page. The Playwright tests (Q15a) use the real server with the scripted interviewer.

## One PR that crosses the line

Q11 needs a small Python change as well as the browser step. The route that serves hidden tests and the `hidden_tests_stage` value in `token-budget/problem.toml` are the web side's to write in Q11, and the server side leaves `api/` and `content_format/` alone while Q11 is open. Q11 must also add the route to `docs/api.md`, and the contract test will fail until it does.

## Shared files

| File | Rule |
|---|---|
| `CHANGELOG.md` | Every PR adds a line under `[Unreleased]`. Merge `main` into the branch just before asking for review, and keep both sides' lines |
| `docs/plans/phase-2.md` | Each PR ticks its own boxes and writes the measured numbers. Nobody ticks another PR's boxes |
| `README.md` | The server side changes it. The web side asks in the PR description if a line should change |
| `.github/workflows/ci.yml` | The web side edits the web job in Q8. The server side does not touch it |
| `scripts/task.sh` | The web side adds web commands only if a name AGENTS.md lists is missing |

Each side works on its own branch, in its own checkout, from `main` or from its parent's branch (see Stacked PRs). Two PRs that are not in the same stack never edit the same file at the same time, except `CHANGELOG.md`.

## Owner review

These PRs wait for the owner's review before merge. The others can merge once CI is green and the owner has looked at them.

- Server: Q3, Q5, Q6, Q7b, Q7c, Q12a, Q13a, Q15b.
- Web: Q8 to Q15a.

A PR that changes what the candidate sees or what the interviewer says needs a real run by the owner before approval, as the plan's live boxes say.

## Rules for both

Both follow [AGENTS.md](../../AGENTS.md). The ones that matter most here:
- Never push to `main`. One logical change for each PR, squash merged by the owner. Stacked PRs name their parent. The title is a Conventional Commit, the description starts with `## Summary`, and `Closes #n` or `Refs #n` sits on its own line.
- No AI credit anywhere: no "generated by" line and no AI `Co-Authored-By`.
- Write the test first. Tests never call a real model. Never read, print or commit `.env`. No secrets in code, the web bundle or logs.
- No new dependency beyond the approved list (D1 in the plan) without asking.
- Commit and push only when the owner says so.
- Run `scripts/task.sh check` before every PR, and `scripts/task.sh e2e` once Q8 exists. Say plainly what could not be run.
- Report measured numbers in the PR, and the plan's perf bars are not lowered to pass.

## When something is unclear

Stop and tell the owner. Do not guess across the line. The owner relays between the two agents, because they do not talk to each other.
