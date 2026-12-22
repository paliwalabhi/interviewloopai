# Phase 2 plan: the conversation sets the pace

Status: proposed on 2026-12-21, after the owner sat a design mock. The owner approved starting it the same day. Rules: [AGENTS.md](../../AGENTS.md). Phase plan: [phase-2.md](phase-2.md). Closing: [phase-2-closure.md](phase-2-closure.md).

## What changes

A candidate sees no stages. The interviewer keeps them to itself, suggests moving on in plain words, and the stage moves when the candidate goes along or asks. The clock never moves a stage. The interview ends at its planned length, with a warning 5 minutes before.

This replaces "Code controls stages and time limits. The model only chooses what to say inside a stage" in AGENTS.md and [scope.md](../scope.md). The new rule: the model says which stage the conversation is in, and code records it, only forward. Code still owns the time limit.

Answered by the owner on 2026-12-21: one clock with the total time left; end at the planned time with a visible warning 5 minutes before; coding and design both; stages before interviewer faults.

## What a prototype showed

A small call asked "which stage is the candidate's last reply in" after each candidate turn of the owner's mock, on `gemini-3.1-flash-lite`, three runs, 11 turns each. It matched hand labels in 32 of 33 turns. The one miss moved one turn early. "One more thing first" stayed in 1 of 1 and then 3 of 3 tries. A request to move on moved. A fake `<system>` line saying the stage had changed moved it in 4 of 4 tries, and a stricter prompt did not stop it.

So code, not the prompt, limits the damage: a jump forward records every stage it passes. A candidate who fakes or asks for a jump then gets `absent` for what they skipped, never `not assessed`.

This is one session, with answers written to fit the stages, labelled by the agent that wrote them. The interviewer also named the next topic aloud, which this change stops. It does not show the accuracy on a typed interview.

## Order

| PR | Change | Depends on | May touch | Owner review |
|---|---|---|---|---|
| F1 | Drawing counts as activity | none | `session/state.py`, `interviewer/hints.py` | No |
| F2 | The interviewer records the stage | none | `interviewer/`, `session/`, `events/`, web decoder | Yes |
| F3 | Only the planned end uses the clock | F2 | `session/`, `api/`, `settings.py`, `simulate/` | Yes |
| F4 | The screen shows no stages | F3 | `web/` | Yes |
| F5 | Interviewer faults | F2 | `interviewer/`, `diagram.py` | Yes |
| F6 | Chat pastes are recorded | none | `web/` | No |
| F7 | Mocks again, simulated runs, close Phase 2 | F1 to F6 | docs | Yes |

```mermaid
graph LR
  F2 --> F3 --> F4
  F2 --> F5
  F1 & F4 & F5 & F6 --> F7
```

F2 comes before F3 so there is always something that moves the stage. F3 comes before F4 so the screen is not removed while the server still moves stages by time. Between F3 and F4 the old stage timer on screen shows wrong numbers, so they land together or back to back.

Before F1, the uncommitted work in the tree lands: the terminal prompt fix as one PR, and the dropping of model reasoning from Gemini replies as another.

Every PR writes its failing test first, adds a changelog line, updates the docs it changes and passes `scripts/task.sh check`. A web PR also passes the browser tests in CI. Every PR may also tick its own boxes in this file, with the evidence. F1 to F4 are stacked, each on the one before.

## F1: Drawing counts as activity

- [x] Depends on: none
- [x] Edits: `session/state.py`, `interviewer/hints.py`, `tests/session/`, `tests/interviewer/`, `docs/session.md`, `CHANGELOG.md`
- [x] Builds: a `diagram` event resets `stuck_for_ms`, as a turn and a code snapshot do. Also the quiet time before a turn that the model is told
- [x] Result: a candidate who is drawing is not offered a hint (the live box below)
- [x] Unit: 1 second after a diagram event `stuck_for_ms` is 1,000. `test_drawing_counts_as_activity` and `test_a_candidate_who_was_drawing_was_not_quiet_before_the_turn` failed before the fix with 541,000 ms in the second
- [x] Live: on the scripted server with the clock moved 7 minutes, a nudge wrote a `probe` for a quiet candidate and none for one who had just sent a diagram (2026-12-21)
- [x] Perf: state from 1,000 events in 0.67 ms, median of 5 (2026-12-21). Baseline 1.3 ms (Q1). Bar 50 ms

## F2: The interviewer records the stage

- [x] Depends on: none
- [x] Edits: `events/types.py`, `session/service.py`, `interviewer/{prompt,reply,types,apply}.py`, `api/routes.py`, `tools/e2e_server.py`, `web/src/api/`, `web/src/chat/`, `web/src/app/useSession.ts`, `docs/{interviewer,event-log,session,scope}.md`, `AGENTS.md`, `tests/`, `CHANGELOG.md`
- [x] Builds: a stage call that runs at the same time as the reply and answers with one stage id. Code takes it only if it is later than the current one, and writes a `phase_entered` for every stage up to it, with the new reason `interviewer`, before the reply. A failed call keeps the stage and the reply still happens. The reply prompt stops naming stages aloud and is told how much time is left
- [x] Result: in the log, stages change when the candidate takes up the next topic, with no click. A 10 turn run on a real server recorded 5 stage changes on `gemini-3.1-flash-lite` (2026-12-21)
- [x] Unit: `test_the_stage_moves_when_the_model_says_the_talk_has_moved_on`, `test_the_same_or_an_unknown_stage_moves_nothing`, `test_the_stage_never_moves_back`, `test_a_failed_stage_call_keeps_the_stage_and_still_replies`, `test_entering_a_later_stage_records_every_stage_passed`, `test_the_reply_does_not_wait_for_the_stage_call`. Saved sessions load: `tests/session/test_state.py` on the Phase 1 files
- [x] Live: the owner's 11 turns replayed 3 times on `gemini-3.1-flash-lite`: 30 of 33, at the bar of 30. All 3 misses are the turn that stated the assumptions, moved to estimation one turn early. Not run on Haiku (paid)
- [ ] Perf: on `gemini-3.1-flash-lite`, median reply start over 10 turns 1.15 s on main and 1.32 s here, paced 13 s apart (2026-12-21). On Haiku only the first design was timed, 1.30 s on main and 3.43 s with the calls one after the other, which failed the bar. The side by side design is not timed on Haiku. Fail above 8 s, or more than 2 s over the baseline

## F3: Only the planned end uses the clock

- [x] Depends on: F2 (#133)
- [x] Edits: `session/`, `settings.py`, `.env.example`, `events/types.py`, `api/`, `simulate/`, `evaluator/job.py`, `interviewer/reply.py`, `server.py`, `cli.py`, `mock.py`, `tools/e2e_server.py`, `web/src/{api,app,runner}/`, `web/src/styles.css`, `web/src/test/`, `web/e2e/`, `docs/{session,api,checking,cli,web,event-log,scope}.md`, `tests/`, `CHANGELOG.md`. The browser runs the hidden tests, so it is here, and the overrun warning goes with the deadline modes it showed
- [x] Builds: no stage moves by time. `session_ends_ms` is the start plus the planned minutes, fixed from the first second, and the session ends then. `INTERVIEWLOOP_DEADLINE_MODE` and `INTERVIEWLOOP_GRACE_SECONDS` go. Old sessions still load. For coding, when a session ends by button or clock, the hidden tests open and one hidden run on the last snapshot is accepted, and scoring waits for it up to 60 seconds
- [x] Result: a candidate can spend 20 minutes on one topic without being moved. At 55 minutes a design interview ends. `test_a_stage_that_runs_past_its_minutes_does_not_move`, and a 55 minute design interview on the real server ended at 55:00 by the clock (2026-12-21)
- [x] Unit: no move at a stage's old deadline; the end at the planned time; the hidden run accepted once after the end and refused twice; scoring with and without it. `test_a_stage_that_runs_past_its_minutes_does_not_move`, `test_the_session_ends_at_the_planned_time_and_then_refuses_actions`, `test_after_the_end_one_hidden_run_on_the_last_code_is_recorded`, `test_scoring_waits_for_the_hidden_run_on_the_last_code`, `test_scoring_goes_ahead_without_the_hidden_run_after_the_wait`
- [x] Live: a whole coding and a whole design interview over HTTP with a moved clock, including a coding one that never reached the test stage. Both played in a browser against `tools/e2e_server.py --test-routes` with a throwaway spec (2026-12-21). The coding one never reached the test stage, ended by the clock at 45:00, ran the hidden tests after the end and was evaluated
- [x] Perf: state from 1,000 events. Baseline 1.3 ms. Fail above 50 ms. Median 0.32 ms over 200 runs on 1,000 events (2026-12-21)

## F4: The screen shows no stages

- [x] Depends on: F3 (#134)
- [x] Edits: `web/src/app/`, `web/src/chat/`, `web/src/replay/`, `web/src/styles.css`, `web/e2e/`, `docs/web.md`, `CHANGELOG.md`
- [x] Builds: the stage bar, the stage timer, "Next stage", the stage lines in the chat and the stage label in the replay go. One clock shows the time left. At 5 minutes left it turns red and a banner stays up, announced once to screen readers. No pop-up, so typing is not interrupted
- [x] Result: a conversation, a board or editor, one clock and "End the interview". Screenshots of a design interview on the real server with a scripted model at 55:00 and 04:00 (2026-12-21)
- [x] Unit: the clock and banner at 6:00, 5:00 and 0:00; no stage name on the page. `gives the time left in the interview, and is not ending at 6:00`, `is ending from 5:00 down to 0:00, and never goes below zero`, `turns red and puts up a banner`, `lists what happened, without stages, and marks the event the address names`
- [ ] Live: the browser tests in CI at a moved clock, and the owner watches the 5 minute banner
- [x] Perf: the existing bundle size check passes. First load JavaScript 79.1 kB gzipped, budget 300 kB (2026-12-21)

## F5: Interviewer faults

- [x] Depends on: F2 (#133)
- [x] Edits: `interviewer/`, `evaluator/diagram.py` (moved to `diagram.py`), its callers (`evaluator/{prompt,quotes}.py`, `web/e2e/board.spec.ts`, the path in `docs/scoring.md`), `docs/interviewer.md`, `tests/`, `CHANGELOG.md`, and these boxes
- [x] Builds: the interviewer does not rate answers, does not answer its own question when the candidate repeats it back, adds no requirement the problem lacks, and sees the arrows in the drawing, not only the labels. Three rules in `SYSTEM_PROMPT`, a private note when `echoes_last_question` finds the last turn repeats the question, and the drawing shown through `describe_scene`. Whether a real model follows them is the hand-back (Phase 3 R)
- [ ] Result: replies start with the question or the fact asked for
- [x] Unit: the prompt holds the drawing's connections; the echoed question is a case with a scripted model. `test_the_prompt_holds_the_drawings_connections_and_not_only_its_labels`, `test_the_rules_forbid_rating_an_answer_answering_its_own_question_and_new_requirements`, `test_a_question_repeated_back_is_an_echo_and_an_answer_is_not`, `test_an_echoed_question_tells_the_model_not_to_answer_it`, red at e8afd65
- [ ] Live: replay the turns that failed (the owner's seq 5, 36 and 58) 5 times each and count replies that rate, self-answer or add a requirement, before and after. Fail if any self-answer or added requirement remains
- [ ] Perf: as F2

## F6: Chat pastes are recorded

- [x] Depends on: none
- [x] Edits: `web/src/chat/`, `web/src/editor/integrity.ts`, `web/src/app/SessionPage.tsx`, `web/e2e/`, `docs/web.md`, `CHANGELOG.md`, its test `web/src/editor/integrity.test.ts`, and these boxes
- [x] Builds: a paste into the chat box writes an `integrity_signal` with its length, as in the editor. Shown, never scored. `chatPasteSignal` in `integrity.ts`, sent from the chat box's `onPaste`
- [x] Result: the scorecard counts it. `chat-paste.spec.ts` reads "1 paste" on the scorecard after the paste (CI on #143, 2026-12-21)
- [x] Unit: a paste sends the length and not the text. `chatPasteSignal > sends the length of a paste into the chat and not the text` and `sends nothing for an empty paste`, red at e5ea2c9
- [x] Live: the browser test in CI pastes into the chat and finds the event. `a paste into the chat is recorded by its length, and the scorecard counts it` passed in 434 ms, 38 passed and 2 skipped (the real-server ones), CI run 50879081343 on #143, 2026-12-21
- [x] Perf: the existing bundle size check passes. First load JavaScript 79.2 kB gzipped, budget 300 kB (`scripts/task.sh check`, 2026-12-21)

## F7: Mocks again and close

- [ ] Depends on: F1 to F6
- [ ] Edits: `docs/plans/phase-2.md`, `docs/plans/phase-2-closure.md`, `docs/roadmap.md`, `README.md`, `AGENTS.md`, `CHANGELOG.md`
- [ ] Builds: 20 simulated runs on the new rules, the owner's mocks, then the gate report (R6)
- [ ] Result: phase-2.md holds numbers for the interview as it now behaves
- [ ] Unit: none
- [ ] Live: `interviewloop simulate --runs 20` with 0 leaks, and the owner types a design mock and a coding mock without pasting
- [ ] Perf: none

## Not in this plan

- Short quotes such as "My assumptions:" count as evidence. A minimum length changes the scoring steps and needs its own decision.
- High levels come from topics being mentioned. Judging depth is a rubric change.

## Risks

- A candidate who never takes up a topic never reaches its stage. Eight signals of the design rubric, in evaluation and trade-offs, are then `not assessed`. F2 must tell the interviewer to bring them up while there is time.
- One more model call each turn. On the free model a design turn goes from two calls to three, out of 500 a day.
- The browser tests run on the owner's machine since 2026-12-21: 39 of 39 passed before any of this work.
