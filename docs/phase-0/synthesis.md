# Arena synthesis: version 1 design

Candidates: c1 (Opus), c2 (Fable), c3 (Sonnet), same brief, none shown the earlier proposal. Judge: Opus. Scores: c1 25, c2 24, c3 25.

Base: c3. Clearest boundaries, and the only one that keeps human raters in the last phase.

Grafts: StatedNumber checks and paste/focus events (c1); command-line scoring, three samples with median, "no other signal flips" (c2).

Changed by the owner: c3's browser sandbox stays for version 1 (the judge and I had recommended the server container).

Changed by me: build order follows the roadmap (evaluator before interface), where c3 built the interviewer first.

Rejected: LiteLLM, Judge0, Piston, one holistic score, a single agent that interviews and scores, c2's one-step freehand band adjustment.

Convergence: all three chose an event log, a pure evaluator, FastAPI, SQLite, Monaco, Excalidraw and an own provider layer.

Not verified: no code was run. Pyodide, the four adapters and the pass bars are untested until Phase 1 and 2.
