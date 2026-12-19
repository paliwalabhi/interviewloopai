# InterviewLoop AI: phased build order

Date: 2026-12-17. Phase 0 is done. Version 1 is Phases 1 to 3, and [scope.md](scope.md) defines it. Later phases are an outline and may change.

Each phase ends with a check. Do not start the next phase until it passes.

| Phase | Build, in this order | Done when |
|---|---|---|
| **0. Decide** (no product code) | Research similar projects; independent design proposals; pick role, level and language; choose the tech stack | First-version scope is written and agreed |
| **1. Evaluation core** | Senior rubrics for coding and system design; session log format; a few questions with hidden tests and design signals; evaluator with quote checking; simulated candidates | Ranks known skill levels correctly, and every quote is found in the log |
| **2. Interview loop** | Code editor with browser execution; diagram board; interviewer agent with hint ladder; evidence report; replay | A full interview runs end to end; solution-leak and injection tests pass |
| **3. Practice launch** | Spoken interviews with a transcript the candidate can correct; session history; feedback and retry | A small group of real users completes interviews |
| **4. Practice growth** | Jobseeker dashboard; progress trends; drills and practice plan; more questions and levels | Users come back, and later unseen questions show improvement |
| **5. More interview types** | Debugging; behavioural | Each type passes its own evaluator check before release |
| **6. Hiring copilot** | Employer dashboard; rubric builder; interviewer notes and probes; audit trail; access control | Company pilot completes |
| **7. Assisted hiring** | AI-run interviews with human decision; appeals; adverse-impact reports | AI-run interviews work end to end, with a human making each decision |
| **8. Validation and trust** | Recruit human raters; sign-in; consent, deletion and retention; rating tool and blind rating; compare raters with each other, then the evaluator with them; fairness tests; legal review; bias tests on pilot data; applicant tracking integrations; locked server sandbox; video; face, emotion and tone analysis | Validity and bias results published, and legal review passes |

Phase 1 status (2026-12-19): the check passes on `claude-haiku-5-5`, see [phase-1.md](plans/phase-1.md#gate-result). After the evaluator prompt change of #126 (2026-12-19), Haiku passed five of six checks in one run and the injection check in 3 of 3 reruns, one injection miss in four runs on that prompt. The free model `gemini-3.1-flash-lite` passes the planted check but still fails padding and injection about one run in two, so only Haiku is offered as evaluator until it passes. The proposed plan for Phase 2 is in [phase-2.md](plans/phase-2.md). Phase 2 does not start until the owner says so.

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
