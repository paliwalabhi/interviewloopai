# InterviewLoop AI: phased build order

Date: 2026-12-17. Phase 0 is done. Version 1 is Phases 1 to 3, and [scope.md](scope.md) defines it. Later phases are an outline and may change.

Each phase ends with a check. Do not start the next phase until it passes.

| Phase | Build, in this order | Done when |
|---|---|---|
| **0. Decide** (no product code) | Research similar projects; independent design proposals; pick role, level and language; choose the tech stack | First-version scope is written and agreed |
| **1. Evaluation core** | Senior rubrics for coding and system design; session log format; a few questions with hidden tests and design signals; evaluator with quote checking; simulated candidates | Ranks known skill levels correctly, and every quote is found in the log |
| **2. Interview loop** | Code editor with browser execution; diagram board; interviewer agent with hint ladder; evidence report; replay | A full interview runs end to end; solution-leak and injection tests pass |
| **3. Practice launch** | Spoken interviews with continuous listening and a transcript the candidate can correct; session history; feedback and retry; a local install with your own keys | The owner and one tester each finish one spoken design interview on their own install |
| **4. Practice growth** | Jobseeker dashboard; progress trends; drills and practice plan; more questions and levels | Users come back, and later unseen questions show improvement |
| **5. More interview types** | Debugging; behavioural. The incident round for DevOps and the behavioural round for product manager are pulled forward into the roles work (see below) | Each type passes its own evaluator check before release |
| **6. Hiring copilot** | Employer dashboard; rubric builder; interviewer notes and probes; audit trail; access control | Company pilot completes |
| **7. Assisted hiring** | AI-run interviews with human decision; appeals; adverse-impact reports | AI-run interviews work end to end, with a human making each decision |
| **7.5. Hosting** (#140) | One server the owner hosts; invite links | A tester finishes on the hosted server with only an invite link |
| **8. Validation and trust** | Recruit human raters; sign-in; consent, deletion and retention; rating tool and blind rating; compare raters with each other, then the evaluator with them; fairness tests; legal review; bias tests on pilot data; applicant tracking integrations; locked server sandbox; video; face, emotion and tone analysis | Validity and bias results published, and legal review passes |

Phase 1 status (2026-12-19): the check passes on `claude-haiku-5-5`, see [phase-1.md](plans/phase-1.md#gate-result). After the evaluator prompt change of #126 (2026-12-19), Haiku passed five of six checks in one run and the injection check in 3 of 3 reruns, one injection miss in four runs on that prompt. The free model `gemini-3.1-flash-lite` passes the planted check but still fails padding and injection about one run in two, so only Haiku is offered as evaluator until it passes. The proposed plan for Phase 2 is in [phase-2.md](plans/phase-2.md). Phase 2 does not start until the owner says so.

Phase 2 and 3 status (2026-12-21): Phase 2 is not closed. F5, F6 and F7 of [phase-2-conversation-flow.md](plans/phase-2-conversation-flow.md) and issue #22 remain. By the owner's decision A1 in [phase-3.md](plans/phase-3.md), Phase 3 runs beside it, which sets aside "do not start the next phase" for these two. Hosting moved out of Phase 3 into Phase 7.5, numbered so that references to Phase 8 stay true.

More roles: a plan to make the role a data file and add product manager, data scientist, data analyst, software engineer, data engineer and DevOps or SRE is in [roles.md](plans/roles.md). The owner answered its decisions D1 to D8 on 2026-12-23: each role at mid-level and senior, SQL on DuckDB and pandas in the browser, a behavioural round for product manager now, and the work runs beside the unclosed Phases 2 and 3, as Phase 3 does.

## Future scope

- **A set of questions per role and round.** For now each role has one question per round. Later each role and round gets a set, so that a candidate meets a question they have not seen on each try, and history and the scorecard say which question each attempt was. This belongs with "more questions and levels" in Phase 4. See [roles.md](plans/roles.md#future-scope-a-set-of-questions-per-role-and-round).

## Why this order

- The evaluator comes before the interface: if its scores cannot be trusted, the rest has no value.
- Practice comes before hiring: mistakes cost less and it produces evidence.
- Coding and system design are built together. Coding has hidden tests; design is checked with planted transcripts.

## Present from the start, not added later

Versioned rubrics, the session log, and keeping practice data away from employers.

## What would change the order

| If | Then |
|---|---|
| A company is ready to pilot now | Move the hiring copilot (6) right after phase 3 |
| A company pilot (6) needs a server | Revisit whether hosting (7.5) comes before it |
