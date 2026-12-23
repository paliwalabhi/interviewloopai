# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Senior software engineers in AI engineering who are practising for interviews, alone on their own laptop, in Chrome or Edge on Linux or macOS.

The testers today are friends and family who are senior engineers. So the design serves a practised engineer, and must also work for someone on their first visit who installed it themselves and has no one beside them. Use plain wording and say what happens next.

Employers and hiring interviewers are not users in version 1.

## Product Purpose

A practice system with one coding interview and one system design interview, typed or spoken, scored with quoted evidence. Success is a candidate finishing a spoken interview on their own install and trusting the scorecard enough to learn from it. Real hiring comes later.

## Positioning

1. **First: a realistic interviewer.** It listens without a talk button, waits through half-finished thoughts, interrupts drift, gives hints from a fixed ladder and never gives the solution.
2. **Second: scores the candidate can check.** Every level rests on quotes of the candidate's own words, code or diagram, which open in a replay, with the missing signals shown as "why not higher".

When the two compete for attention, the interview comes first.

## Operating Context

- A coding interview takes about 45 minutes and a design interview about 55.
- Coding: read an underspecified problem, ask questions, state an approach, write Python, run tests, answer an extension. The editor sits beside the conversation.
- Design: gather requirements, estimate, define interfaces and data, draw on a board, go deep, plan evaluation, handle a failure. The board sits beside the conversation.
- Speaking uses the microphone and speaker, with headphones. Typing is always available.
- After the interview: scorecard, replay, history, retry, export and feedback.

## Capabilities and Constraints

- Runs locally with the user's own model keys. The server serves a static React app. A hosted version comes later.
- The interview screen is general: one work area that holds code, drawing or written text, showing only what the problem needs. Writing is not built yet.
- The interface shows no interview stages.
- The server owns time. One clock shows the time left, with a warning at 5 minutes or less.
- Audio is never stored. The transcript is the record, and spoken lines can be corrected only during the interview.
- Every score is labelled "not yet validated against human interviewers".
- Paste and focus loss are recorded and shown, never scored. No face, emotion or tone analysis.
- The first page load may fetch at most 300 kB of gzipped JavaScript. The editor, board and Python runtime load later.
- Version 1 has no progress dashboard and no score trends between attempts.

## Brand Commitments

The name is InterviewLoop AI. No logo, palette, typeface or voice has been committed.

Ease of use comes before a bold look. The interface follows familiar product conventions, in light and dark following the system setting. Quality references, not to be copied: Linear, CoderPad, Google Meet, Google Docs.

## Evidence on Hand

- Two problems: `content/problems/token-budget` (coding) and `content/problems/shared-case` (design).
- The evaluator passes its six checks on Claude Haiku 5.5 (`docs/plans/phase-1.md`). This shows consistency with the rubric, not agreement with human interviewers.
- There are no testimonials, user numbers or comparisons with other products. Do not invent any.

## Product Principles

1. The interview is the product. During a session, keep attention on the problem, the work and the conversation.
2. Behave like an interviewer, not a tutor: no stage map, no solution, hints only from the ladder.
3. Show the evidence behind every judgment, and say plainly when something is not assessed, failed or uncertain.
4. Be honest about what leaves the machine, what is stored and what it costs.
5. A first-time user should be able to finish without help.

## Accessibility & Inclusion

Sensible basics, with no formal standard: readable contrast, keyboard use for every action, and typing as a full alternative to speaking. Keep the screen reader announcement that already exists for the time warning.
