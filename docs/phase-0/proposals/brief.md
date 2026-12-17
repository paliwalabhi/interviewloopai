# Design proposal brief: InterviewLoop AI

Write an independent design proposal for version 1, from first principles. Planning only: write no product code.

## Product
A system for practising tech interviews that companies can later also use for real hiring (interviewer, evaluator and more).

## Decided by the owner
- Open source. For now only the owner's friends and family test it. The owner makes the judgements.
- Version 1: senior software engineer level. Coding (Python only) AND system design.
- Must support Claude, Gemini, OpenAI and other models.
- Spoken interviews matter: voice arrives at the practice launch (third build phase). Video plus face, emotion and tone analysis are wanted, in the last phase only. Consent, deletion, legal review, human raters and bias testing are also deferred to the last phase (settled, do not argue it).
- Build with tests first.
- Practice data is never visible to employers.

## Topics the design must cover
Validating the evaluator against experienced human interviewers, fairness and bias testing, explainable scores, human review, candidate consent, data privacy, cheating.

## The proposal must contain
1. Version 1 scope: in, out, and why.
2. The interview flow for coding and for system design.
3. Components and their boundaries, with the core data shapes as typed sketches.
4. How the evaluator scores, and how you would check it is right, especially for system design, where there are no hidden tests.
5. Tech stack with reasons, including the model provider layer, the code sandbox and how friends and family run it.
6. Build order with a falsifiable "done" check per step.
7. Biggest risks, the assumptions you made, and the choices only the owner can make.
8. A short note of alternatives you rejected.

## Grounding
Research on similar projects (verify nothing further unless you need to):
docs/phase-0/research-open-source.md
docs/phase-0/research-commercial.md
Do not read any other file under this repository, or anything outside your own output folder in the arena directory. Your proposal must be your own.
Keep it under 2500 words.
