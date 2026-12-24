# Plan: automated content review

Status: CR1, CR2, CR3 and CR5 are merged. CR2's critic met its bar on Claude Haiku. CR4 is built, and its live and perf bars are open. CR3, CR4 and CR5 have not run on a real model. CR6 is not started. The owner decided on 2026-12-24 that automated gates replace human review of content. Rules: [AGENTS.md](../../AGENTS.md). Scope: [scope.md](../scope.md). The owner gave the go to start.

## Goal

Automated gates replace human review of every problem, rubric, interviewer instruction and label. No person reads content for it to ship. [roles.md](roles.md) calls for 30 rubrics and 90 planted sessions.

## What changes

A new command, `interviewloop review`, checks a problem folder with fixed rules and a model critic, and can draft a revision. The evaluator checks run on every rubric, on generated planted sessions. The review rule in AGENTS.md changes last, after the gates have evidence.

## The gate

Content ships when every row passes. A failed or missing result blocks it. Nothing passes to a person by default.

| Replaces the owner's review of | Automated gate | When it does not pass |
|---|---|---|
| A problem, its facts, hints and stage goals | Rules (CR1), critic (CR2), dry runs (CR5) | The writer revises, at most three rounds (CR4). Then the content is blocked |
| A rubric | Rules, critic, and the six evaluator checks | The same |
| A planted session label | The session's signal list and a blind verifier agree (CR3) | A third model from another family decides. With no two-to-one result, the signal is rewritten |
| A sample of whole problems | An auditor model that neither wrote nor critiqued the content reads each whole problem (CR6) | The content is blocked |

The owner still merges PRs and sets the budget for paid runs. Those are not content reviews.

The review tool runs while content is written. The server never imports it. It uses the existing model layer and adds no dependency.

A writer-critic loop improves drafts. The exam that judges a draft stays outside the loop: the writer never sees the planted sessions, their labels or the check results.

## Order

| PR | Change | Depends on |
|---|---|---|
| CR1 | Rule checker | none |
| CR2 | Planted faults and the model critic | CR1 |
| CR3 | Generated planted sessions, checked blind | none |
| CR4 | Writer-critic loop | CR2, and CR2's bar met |
| CR5 | Dry-run interviews for every problem | CR3 |
| CR6 | Automated gate, and the new review rule | CR2, CR3, CR4, CR5 |

```mermaid
graph LR
  CR1 --> CR2 --> CR4
  CR3 --> CR5
  CR2 --> CR6
  CR3 --> CR6
  CR4 --> CR6
  CR5 --> CR6
```

CR1 to CR2 and CR3 are independent and may be built side by side. CR6 waits for CR4, because the loop is what handles a failed gate.

The roles work this builds on is merged. Since #178 the evaluator checks use the rubric of each session's job level, so no PR here has to add that. The six checks are the ones in [checking.md](../checking.md).

Every PR writes its failing test first as its own commit, adds a changelog line, updates the docs it changes and passes `scripts/task.sh check`. Tests use scripted fake models. A live box that needs a key is handed to the owner, who sets the budget. Every bar below is a starting proposal, set before the run and not lowered to pass.

## What a prototype showed

A throwaway rule script, run on 2026-12-24 over the eight rubrics at commit 5b48e16 (119 signals), flagged 11 signals for asking two things. It flagged no vague words, no unobservable verbs, no near-duplicate questions and no dimension with one signal. Several of the 11 look like a deliberate two-part bar. So rules guard new drafts against plain mistakes and do not replace a reader. Whether a model critic does is unproven, and CR2 tests it.

## CR1: Rule checker

- [x] Depends on: none. Evidence: no parent PR
- [x] Edits: `src/interviewloop/review/`, `src/interviewloop/cli.py`, `tests/review/`, `docs/content-review.md`, `docs/cli.md`, `CHANGELOG.md`, `README.md` (added while building: AGENTS.md's definition of done asks for it with a new command), this plan. Evidence: `git diff --stat 40d9514` lists only these files
- [x] Builds: `interviewloop review <problem-folder>`. A finding is `{rule, file, target, message, severity}`, where `severity` is `error` or `warning`. Errors: a vague word or an unobservable verb in a signal, two near-identical questions, a hint that holds rubric text. Warnings: a question that asks two things, a count of dimensions outside [rubric-guide.md](../rubric-guide.md)'s 5 to 8. It reuses `load_problem_rubrics` and `leaked_strings`. Evidence: `tests/review/test_rules.py`
- [x] Result: the command on `content/problems/shared-case` prints a warning for `ar_components` and exits 0. On a copy with a vague word it exits 1 and names the signal. Evidence: `uv run interviewloop review content/problems/shared-case` prints `warning two-asks rubric.toml ar_components: asks two things: 'and what'`, and one for `tf_alternative`, and exits 0. On a copy with "clearly" added to `ar_components` it prints `error vague-word rubric.toml ar_components: vague word: 'clearly'` and exits 1
- [x] Unit: `tests/review/test_rules.py`, one case that fires and one that does not for each rule. Evidence: `scripts/task.sh check` passed
- [x] Live: in its own worktree, run the command on all five problem folders. Pass when it exits 0 on each, or each error is a real fault that this PR's description lists. Evidence: all five folders exit 0, with 11 `two-asks` warnings and no error
- [x] Perf: wall time over five folders, `time` around the command. No trunk baseline, as the command is new. Fails above 5 seconds. Evidence: `time` around five `uv run interviewloop review` calls gave 2.9 s to 4.1 s on an 8-core machine

## CR2: Planted faults and the model critic

- [x] Depends on: CR1. Evidence: commit da8711b (#184) is on main
- [x] Edits: `src/interviewloop/review/`, `fixtures/review/`, `src/interviewloop/cli.py`, `src/interviewloop/checks/preflight.py`, `tests/review/`, `docs/content-review.md`, `docs/cli.md`, `CHANGELOG.md`, `README.md`, this plan. `preflight.py` (one call per unit), `docs/cli.md` and `README.md` were added while building. Evidence: `git diff --stat origin/main` lists only these
- [x] Builds: 20 faults applied to copies of real content, each naming the file, the change and the signal or field at fault. They cover a wrong reference range, a signal no quote could prove, a mid rubric stricter than the senior one, two signals asking one thing in different words, facts that contradict the statement, and a hint that gives the answer away. `review --critic <provider:model>` asks the model for findings in the CR1 shape, each naming a target and a rule, of rubric-guide.md or of the fault kinds it does not cover. Code drops a finding whose target does not exist, and counts it. `review --critic ... --faults <file>` reports faults caught and findings on unchanged content. Half the faults are used to tune the prompt, in `fixtures/review/faults-tune.toml`, and the other half only to measure, in `fixtures/review/faults-held.toml`, written by someone who has not read the prompt. Evidence: `tests/review/test_critic.py` checks both fault files, and `faults-held.toml` is commit 3622b33
- [x] Result: a report with faults caught out of 10 held-out, false findings per unchanged rubric, the model, the prompt hash and the spend. Evidence: `docs/reports/2026-12-24-critic-haiku-held.md`
- [x] Unit: fake critic tests for the report's counts, the dropped target and a fault that fails to apply. Evidence: `tests/review/test_critic.py`, and `scripts/task.sh check` passed
- [x] Live (key): the held-out faults run on one model that did not write the content. Pass when it catches at least 7 of the 10 held-out faults with at most 3 false findings per unchanged rubric. If it fails, CR4 and CR6 do not start. Change the model or prompt and measure on new held-out faults. Evidence: `docs/reports/2026-12-24-critic-haiku-held.md`, on `anthropic:claude-haiku-5-5`, prompt 18b8939df9bb: 7 of 10 caught, 0.43 findings per unchanged rubric. It passes with no margin. Both unprovable-signal faults were missed. Which model wrote the content is not recorded, so it may share the author's blind spots
- [x] Perf: model calls and dollars per problem folder, from the report. Fails above 0.10 dollars. Evidence: `docs/reports/2026-12-24-critic-haiku-held.md`, $0.0216 for 18 calls

## CR3: Generated planted sessions

- [x] Depends on: none. Evidence: it uses nothing from CR2's critic. The branch is stacked on CR2 only to share `cli.py`
- [x] Edits: `src/interviewloop/review/`, `fixtures/generated/`, `src/interviewloop/cli.py`, `tests/review/`, `tests/fixtures/`, `docs/planted-sessions.md`, `CHANGELOG.md`, this plan. Added while building: `docs/cli.md`, `docs/content-review.md` and `README.md` (a new command), `src/interviewloop/evaluator/evaluate.py` (`retry_message` is now public, so the labeller retries as the evaluator does) and `src/interviewloop/checks/planted.py` (`mean_level` is now public, for the report's ranking). Evidence: `git diff --stat feat/content-review-critic` lists only these
- [x] Builds: code picks which signals a weak, mid and strong session shows. A writer model turns that list into a session. A verifier model from another family labels the session without the list, and `check_quotes` checks its quotes. Where the two disagree, a third model from another family labels that signal blind, and two of the three answers decide. With no such result the signal is flagged for rewriting and the rubric is blocked. Case and behavioural rounds first, because they need no code or test runs. Evidence: `tests/review/test_generate.py`, `tests/review/test_label.py`
- [ ] Result: three sessions and their labels for one rubric, with a list of the flagged signals
- [x] Unit: fake models for agreement, a two-to-one decision, no decision, an invented quote and a session outside 40 to 80 events. Evidence: `tests/review/test_generate.py`, and `scripts/task.sh check` passed
- [ ] Live (key): first the verifier labels the six owner-labelled sessions blind. Pass when it matches at least 90% of core labels. Then it labels the 18 product manager sessions in `fixtures/product-manager/` blind, which replaces the owner review of their labels that roles.md leaves open. Then generate the three sessions for `pm-sharing-drop` senior. Pass when at most 10% of signals need the third model, none is left undecided and the labels rank weak below mid below strong
- [ ] Perf: dollars per rubric for three sessions, from the report. Fails above 0.50 dollars

## CR4: Writer-critic loop

- [x] Depends on: CR2 with its live bar met. Evidence: `docs/reports/2026-12-24-critic-haiku-held.md`, 7 of 10
- [x] Edits: `src/interviewloop/review/`, `src/interviewloop/cli.py`, `tests/review/`, `docs/content-review.md`, `CHANGELOG.md`, this plan. Added while building: `docs/cli.md` and `README.md` (a new option). Evidence: `git diff --stat 3c628ef` lists only these
- [x] Builds: `review --revise --writer <provider:model> --critic <provider:model>`. A round runs the rules, then the critic, then the writer on their findings. It stops with no errors or after three rounds. The draft, the findings of each round and the items still open go to `check-runs/review/<run-id>/`. It never writes `content/`, `fixtures/` or a threshold. A changed rubric gets a higher `version`. The writer and critic must be different model families. The critic does not read the third round's change, to stay inside the Perf bar, and the report says so. `--faults` with `--revise` was added for the Live box. Evidence: `tests/review/test_revise.py`
- [x] Result: a draft folder that loads, and a list of what is still open. Evidence: `test_the_loop_stops_when_no_error_is_left` and `test_the_loop_ends_after_three_rounds_and_lists_what_is_open`, with fake models
- [x] Unit: fakes for a loop that converges, one that reaches three rounds, a draft that does not load, and a writer that drops a flagged signal, which is reported as a removal. Evidence: `tests/review/test_revise.py`, and `scripts/task.sh check` passed
- [x] Live (key): revise the 10 tuning faults from CR2. Pass when at least 7 drafts clear the fault and no draft removes a signal the fault did not touch. Evidence: `docs/reports/2026-12-24-loop-tune-scoped.md`: 9 of 10 cleared, no draft removed a signal the fault did not touch, and every change is in a part an error names. An earlier run (`docs/reports/2026-12-24-loop-tune.md`) let the writer change other parts and weakened them. Inside a named part a draft can still narrow a range or lower a bar, and it turns level 3 hints into questions, because the critic calls a strong hint an error. CR6 needs both settled before it accepts a draft
- [x] Perf: model calls per run. Fails above 7, which is three critic calls, three writer calls and one retry. Evidence: `docs/reports/2026-12-24-loop-tune-scoped.md`: at most 5 calls in one run, $0.0277 in all

## CR5: Dry-run interviews

- [ ] Depends on: CR3
- [x] Edits: `src/interviewloop/simulate/`, `tests/simulate/`, `docs/checking.md`, `CHANGELOG.md`, this plan. Added while building: `src/interviewloop/cli.py` (the `--sessions` option) and `docs/cli.md`. Evidence: `git diff --stat feat/content-review-sessions` lists only these
- [x] Builds: `simulate --sessions <file>...` replays the candidate side of a planted or generated session for any problem and job level. It reports, for each signal with a `stage`, whether the run reached that stage, along with the existing leak, time and injection results. A stage is reached when something was said in it, so a jumped stage is not. Evidence: `tests/simulate/test_simulate_replay.py`, and three sessions written by `review --generate` with fake models replay with 3 of 3 runs passing
- [x] Result: a report that names each signal a candidate never had the chance to show. Evidence: `test_a_skipped_stage_is_named_and_fails_the_strong_run` and `test_a_weak_replay_that_stops_early_is_shown_and_does_not_fail`
- [x] Unit: a scripted interviewer that skips a stage, and one that leaks. Evidence: `test_a_skipped_stage_is_named_and_fails_the_strong_run`, `test_a_leaking_replay_fails`, and `scripts/task.sh check` passed
- [ ] Live (key): weak, mid and strong replays for the three product manager problems. Pass when no run leaks, all stay in time and the strong run reaches every stage
- [ ] Perf: dollars for one problem's runs, held under `simulate --max-spend-usd`. Fails above 0.25 dollars

## CR6: Automated gate and the new review rule

- [ ] Depends on: CR2, CR3, CR4, CR5
- Open from CR3: generated sessions list no deletable signal, so the deletion check cannot pass on them. Settle how deletable signals are found before building the gate
- [ ] Edits: `src/interviewloop/review/`, `src/interviewloop/cli.py`, `tests/review/`, `tests/content/`, `AGENTS.md`, `docs/scope.md`, `docs/rubric-guide.md`, `docs/test-case-guide.md`, `docs/planted-sessions.md`, `docs/content-review.md`, `docs/plans/roles.md`, `CHANGELOG.md`, this plan
- [ ] Builds: `review --gate <problem-folder>` gathers the rule, critic, check and dry-run results, runs the auditor, and writes a result file under `content/reviews/` with the models, prompt hashes and a hash of each content file. A test fails when a problem has no passing result for its current files, so CI blocks changed content without calling a model. AGENTS.md and scope.md then say that content ships when the gate passes, in place of the owner's review. roles.md's owner review boxes become gate boxes
- [ ] Result: the gate passes or blocks each problem and names the failing item. Editing a rubric after a pass turns CI red
- [ ] Unit: a passing folder, a failing one, a missing result, a changed file after a pass, and an auditor from the same family as the writer, which is refused
- [ ] Live (key): run the gate on copies of one problem, each with a new fault that CR2 never used. Pass when it blocks at least 7 of 10 and passes the unchanged copy
- [ ] Perf: dollars for a full gate on one problem with two rubrics, from the result file. Fails above 1.50 dollars

## Next steps

As of 2026-12-24. CR1, CR2, CR3 and CR5 are merged. CR4 is in #198.

Decide first:

1. May a level 3 hint state the approach? The critic calls a direct one an error, so the loop turns it into a vague question. Recommended: yes, because it is the last resort and already caps the score. The critic would flag only a hint that gives the whole solution. A changed critic prompt needs new held-out faults and a new run (CR2).

Then, in order:

2. Stop a draft from narrowing a reference range or lowering a bar inside a named part. Both happened in `docs/reports/2026-12-24-loop-tune-scoped.md`.
3. Settle how deletable signals are found, or generated sessions cannot pass the deletion check.
4. Run CR3 live: blind labelling, then generated sessions. It needs Gemini, Anthropic and Groq keys. Commands are in #190.
5. Run CR5 live: dry runs on the product manager problems. It needs an Anthropic key. The command is in #191.
6. Build CR6, the gate and the new review rule. Until it merges, the owner reviews all new content.

Outside the plan, found while building it:

- The spend ledger path is relative to the folder a command runs from (`./interviewloop-spend.db`), so each folder has its own ledger and its own monthly cap.
- The critic missed both unprovable-signal faults in the held-out set.

## Limits

- Passing these gates shows that content is well formed and that the evaluator follows it consistently. It does not show that a human interviewer would agree. That is Phase 8, and every score keeps its "not yet validated" label.
- Generated candidates are tidier than real ones. Tester sessions are not committed, so real use reaches this only as faults that a tester or the owner reports.
- Models can share a blind spot, and no gate here will see it. A wrong fact or an unfair signal can then reach a candidate.
- The gates cannot show that a problem is original. The loader requires a source and a licence, and the critic can only flag a likeness it recognises.
- The six sessions the owner already labelled stay as the check on the verifier. They cover coding and design only.

## Open for the owner

- A shared rubric per round type, with a few signals per problem, would cut what needs review more than any gate here. It changes the rubric format and every version, so it needs its own decision. This plan works with or without it.
- Until CR6 merges, no gate exists, so new content still needs the owner's review.
