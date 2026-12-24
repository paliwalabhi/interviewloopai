---
version: 1
slug: "web-src-app-sessionpage-tsx"
primary_target: "web/src/app/SessionPage.tsx"
related_targets: []
---

# Interview session screen

Mode: Operate. A senior engineer alone on a laptop for 45 to 55 minutes, spoken or typed.
Job: work on the problem while talking with an interviewer, then understand the score.
Brief confirmed 2026-12-23. First build: the live screen. Later: the pre-interview notice with a mic check, and the scorecard.

## Direction contract

THESIS: A plain, familiar interview workspace; the work is the page. Refuses novelty in navigation and controls.
OWN-WORLD: Neutral surfaces, one blue accent, system fonts, light and dark from the system. Bar: Linear, CoderPad, Google Meet, Google Docs.
STORY: The candidate sees the problem, works, always knows whether they are heard, and ends on purpose.
FIRST VIEWPORT: Top bar (title, time left, End). Work area left with the collapsible problem above it. 340px interviewer column right: mic level circle, state, current line, Mute, Type, Transcript. No page scroll on a laptop.
FORM: seed: none (pinned), "we are going with easy to use so lets go with the usual". Roll reference seed:d25ec2733c858ed7.
FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"

## Open

- Writing surface is not built; it changes saved data and needs approval.
- No "thinking" voice state: the server does not report it.
