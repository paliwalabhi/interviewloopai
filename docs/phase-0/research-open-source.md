# Open source AI interview projects: what exists and what we can reuse

Research date: 2026-12-17. Metadata (stars, licence, last commit) comes from the GitHub API on that date. "Last commit" is the newest commit on the default branch. Judgements about what works come from reading a shallow clone of each repository in a scratch folder outside the project. No cloned code was run, so "works" means "the code path exists and is wired up", not "observed running". Anything taken only from a README is marked **(README only)**.

## Summary: what matters for us

1. **Two of the four named projects are real and two are near-misses.** DeepInterview exists (ngoanpv/DeepInterview). "OpenMock" has no established project behind it. The only AI interview repo with that name is dharbuzov/openmock (0 stars, created 2026-09-28). The ildrm and Algorithmic-Hunter repos exist, but each is a single commit. ildrm is a scaffold with a mock LLM. Algorithmic-Hunter is about 600 lines of browser JavaScript.
2. **Almost no AI mock interviewer runs the candidate's code.** DeepInterview, OpenMock, ildrm, Algorithmic-Hunter, IliaLarchenko/Interviewer, Aural, liftoff and adrianhajdin all grade code (if any) by asking an LLM to read it. Only four projects execute code and feed the result into the score. sysprog21/codetrial runs Pyodide and JS in browser workers and sends C, C++ and Java to Compiler Explorer. JatinRawal30/Cognify-AI and xgwangdl/AI-Interview use hardened `docker run`. nishant-Tiwari24/cracked runs differential random tests through the user's own coding agent. Running code and grading on the result is still a gap in this space, and our coding-first scope can fill it.
3. **Evidence-cited scoring is rare. Where it exists, it is enforced in different ways.** Here are the strongest patterns found, ordered by how much they guarantee:
   - ildrm: a score cannot be built without `evidence_ids`, and each evidence item points to a transcript segment with `start_ms`/`end_ms`. A human reviewer must approve every score. This is a schema only, with no real model behind it.
   - OpenMock: the evaluator's JSON schema constrains `messageId` to an enum of real message IDs and rejects unknown IDs. Its rating vocabulary separates "not-demonstrated" from "not-assessed".
   - codetrial: the schema puts `evidence` before `score`, so the model names what it saw before it scores. Communication is scored null when there is not enough evidence. A rule table rejects personality and delivery judgements. A deterministic evidence ledger records code, test and turn facts with provenance (browser claim, server observation, derived).
   - xgwangdl: evidence carries a quote plus `startSeconds`/`endSeconds` into the recording. Its rule is "anything objectively checkable is never given to the model". Tests decide coding questions, SQLite decides SQL, and the LLM only scores short answers.
   - DeepInterview: evidence is a free-text string the LLM writes. It is not checked against the transcript. An optional second pass re-checks low scores against the raw transcript.
4. **sysprog21/codetrial is the closest match to our coding-first goal. It is also the most mature.** It is MIT licensed, has about 2,100 commits, and was last committed 2026-12-17. Its parts are a single Rust binary, LiveKit voice, Gemini Live, 151 problems with judges, a whiteboard mode and a scored report. Its stack (Rust, LiveKit Cloud, Gemini only) is narrow. Its problem bank rewrites LeetCode problems, and it cites the original numbers in a `source` field. The design patterns and the evidence-ledger idea are more reusable than the code.
5. **Sandbox choice.** Judge0 is GPL-3.0 and has had sandbox-escape CVEs (CVE-2024-28185, CVE-2024-28189, per its own README). Since 2026-02-15, Piston's public API grants keys only to qualifying non-commercial educational projects, and the README excludes individual and portfolio projects. Self-hosting either one needs a privileged container. For a friends-and-family first version, two options look cheapest:
   - **Browser-side execution**: Pyodide for Python and a Worker for JS. It needs no server sandbox, and codetrial proves the approach.
   - **One hardened `docker run`**: `--network none --read-only --cap-drop ALL --user nobody --pids-limit --memory`. Cognify and xgwangdl both use this flag set.

   gVisor, nsjail and Firecracker are the upgrade path when untrusted strangers or real hiring arrive.
6. **Editor**: Monaco (MIT) is the default in every project that has an editor (OpenMock, Aural, trio-interview, Cognify, Sailnagale). CodeMirror 6 moved off GitHub in April 2026 (`codemirror/dev` is archived and points to code.haverbeke.berlin). It is still published on npm.
7. **Ideas worth taking even where the code is not reusable:**
   - IliaLarchenko/Interviewer's LLM-simulated candidate plus grader harness, which tests interviewer quality (problem leaks, hint discipline, mistakes).
   - cracked's rubric, which has anchored 0-10 bands, a weighted overall, and hard caps tied to hint level and failing tests.
   - Cognify's public tests versus hidden tests.
   - The hiring-mode design in ildrm and trio-interview: human review, an audit log, and AGPL implications.

## Comparison table

| Project | Stars | Licence | Last commit | Real code? | Runs candidate code? | Scores cite evidence? |
|---|---|---|---|---|---|---|
| [ngoanpv/DeepInterview](https://github.com/ngoanpv/DeepInterview) | 86 | Apache-2.0 (open-core seam) | 2026-09-18 (pushed 2026-11-16) | Yes, substantial | No | Free-text evidence, unverified |
| [dharbuzov/openmock](https://github.com/dharbuzov/openmock) ("OpenMock", name match only) | 0 | Apache-2.0 | 2026-10-12 | Yes, moderate (~3.3k lines of lib) | No (Monaco editor only) | Yes, messageId constrained to real IDs |
| [ildrm/open-source-ai-interview-platform](https://github.com/ildrm/open-source-ai-interview-platform) | 4 | MIT | 2026-07-30 (single commit) | Scaffold. Workers are stubs, mock LLM | No | Schema requires evidence IDs plus timestamps, human approval |
| [Algorithmic-Hunter/interview--simulator](https://github.com/Algorithmic-Hunter/interview--simulator) | 0 | MIT | 2026-12-14 (single commit) | Tiny (595 lines) | No | No |
| [sysprog21/codetrial](https://github.com/sysprog21/codetrial) | 244 | MIT | 2026-12-17 | Yes, large and active | Yes: Pyodide/JS in Worker, C/C++/Java via godbolt.org | Yes, evidence-before-score plus deterministic ledger |
| [IliaLarchenko/Interviewer](https://github.com/IliaLarchenko/Interviewer) | 127 | Apache-2.0 | 2024-08-17 | Yes, small (Gradio) | No | No (LLM feedback) |
| [1146345502/aural-oss](https://github.com/1146345502/aural-oss) | 242 | MIT | 2026-10-14 | Yes, large | No (Monaco display) | Partly: 1-10 per criterion with reasoning, "notable quotes" |
| [xgwangdl/AI-Interview](https://github.com/xgwangdl/AI-Interview) | 271 | Apache-2.0 | 2026-11-20 | Yes, large (Java/Spring) | Yes: hardened `docker run` | Yes: quote plus video timestamps |
| [JatinRawal30/Cognify-AI](https://github.com/JatinRawal30/Cognify-AI) | 4 | MIT | 2026-12-14 | Yes, moderate | Yes: hardened `docker run`, public plus hidden tests | Partly: test results fed in, no citations |
| [nishant-Tiwari24/cracked](https://github.com/nishant-Tiwari24/cracked) | 391 | MIT | 2026-11-14 | Agent skills (Markdown), not an app | Yes, via the user's coding agent | Rubric-anchored, no structured citations |
| [guicheffer/trio-interview](https://github.com/guicheffer/trio-interview) | 3 | AGPL-3.0 | 2026-12-14 | Yes, moderate | Yes, in a real terminal on the interviewer's machine | Human judges. Evaluator is a Claude Code skill |
| [adrianhajdin/ai_mock_interviews](https://github.com/adrianhajdin/ai_mock_interviews) | 577 | None | 2025-03-29 | Tutorial app | No | No |
| [Tameyer41/liftoff](https://github.com/Tameyer41/liftoff) | 1,535 | MIT | 2023-06-07 | Small, stale | No | No |
| [Sailnagale/OpenMock-Interview-Platform](https://github.com/Sailnagale/OpenMock-Interview-Platform) | 0 | None | 2026-05-21 | Student project | No (LLM judges code, defaults to 50 on error) | No |

## The four named projects

### DeepInterview: exists

- URL: https://github.com/ngoanpv/DeepInterview. Apache-2.0, 86 stars, created 2026-06-08, last default-branch commit 2026-09-18, last push 2026-11-16.
- Stack: Python agent (`livekit-agents`, LangGraph prep graph), Next.js web app, Supabase auth and storage, Cloudflare R2, JSON Schema contracts shared between Python and TS, Docker Compose. Has local-model and OpenRouter docs **(README only)**.
- What works, judged from code:
  - A live voice interviewer on LiveKit with persona handoffs (`CodingRoundAgent`, `BehavioralAgent`), a CV and job-description prep graph, post-interview scoring, a report page and a spaced-repetition "prep coach".
  - About 25 Python test files, including report-regression and round-trip tests.
  - The coding round is spoken only. There is no editor and no execution anywhere in the repo.
- Scoring: `post/evaluator.py` scores each answered question 0-5 against the question rubric with one LLM call. The code forces the competency name and derives the band (weak/developing/solid/strong) from the number instead of trusting the model. It averages repeated competencies and skips unanswered questions, so they do not count as weak.
- Evidence: the model writes `evidence` as a free-text string. Nothing checks it against the transcript. An optional, off-by-default `post/verifier.py` re-checks weak and developing scores against the raw transcript excerpt.
- Open-core: `packages/ee` is a stub that a commercial edition replaces.
- Reusable: the deterministic band derivation, isolation of failures per question, the adversarial re-check pattern, and the shared JSON Schema contract between Python and TS. The LiveKit worker is a reference if we add voice.

### OpenMock: no established project. The nearest match is dharbuzov/openmock

- No widely used "OpenMock" AI interview project was found on GitHub or the web. Searches for "OpenMock" return checkr/openmock, an unrelated HTTP/gRPC mocking tool with 161 stars. The only AI-interview repo named openmock is https://github.com/dharbuzov/openmock. It has 0 stars, Apache-2.0, was created 2026-09-28 and last committed 2026-10-12. A second, unrelated repo, Sailnagale/OpenMock-Interview-Platform, is listed separately. **Treat the identification as unverified** unless the person who named it meant this repo.
- Stack: Next.js 16, React, the Vercel AI SDK (OpenAI and Anthropic, BYOK in the browser), Ollama for local models, Monaco for the code workspace, Excalidraw for system design, and a Python speech service for local STT/TTS. Interviews and problems are Markdown content files: 15 DSA problems, 10 system design problems and 1 behavioral problem.
- What works, judged from code: a stage-based interview engine driven by interview definitions, with 3.3k lines in `src/lib/interview` and `src/lib/ai`. It has a code workspace and a diagram workspace, voice, and about 40 test files. Session storage is the browser's local storage.
- Scoring: a holistic evaluator prompt (`content/prompts/evaluator.md`) produces per-competency ratings and a hire recommendation. The prompt separates "not-demonstrated" (the candidate had a chance) from "not-assessed" (the process gave no chance). It also tells the model not to claim workspace code was executed.
- Evidence: the result schema has `evidence[]` items with `observation`, an optional `messageId` and `stage`. `src/lib/ai/evaluation.ts` builds the `messageId` field as a Zod enum of the real message IDs and rejects results that cite an unknown ID. This is the cleanest "evidence must point at something real" mechanism found among the AI-scored projects.
- Code execution: none. Monaco is used for editing only.
- Reusable: the competency rating vocabulary, the messageId-enum trick, the content-as-Markdown layout for problems, and the evaluator prompt text (Apache-2.0).

### ildrm/open-source-ai-interview-platform: exists, but is a scaffold

- URL: https://github.com/ildrm/open-source-ai-interview-platform. MIT, 4 stars, one commit ("init commit", 2026-07-30), 104 files.
- The README claims React, FastAPI, Whisper, Llama, LiveKit, Docker and Kubernetes. In the code, `apps/ai-worker/main.py` has a `MockLLM` and a loop that prints "ready". The media, background and realtime workers are 23-45 line stubs. The API keeps everything in an in-memory `Store`. No Whisper or Llama integration exists. **Nearly everything in the README is unimplemented.**
- Worth reading anyway: `apps/api/openinterview/domain.py`. It models hiring-grade scoring well:
  - `EvidenceItem` has `transcript_segment_id`, `quote`, `start_ms` and `end_ms`.
  - `SuggestedScore` (1-4) fails validation without `evidence_ids` and carries `why_not_higher`, `confidence` and `human_review_required=True`.
  - `ReviewDecision` needs evidence IDs and an `expected_version` for optimistic concurrency.
  - `AuditEvent` stores before and after values.
  - Transcript corrections keep the original text.
- Docs include an ADR on mandatory human review, consent, retention and a threat model. These are useful as a checklist for the later "real hiring" phase.
- Code execution: none.

### Algorithmic-Hunter/interview--simulator: exists, tiny

- URL: https://github.com/Algorithmic-Hunter/interview--simulator. Note the double hyphen; `interview-simulator` returns 404. MIT, 0 stars, one commit (2026-12-14), 595 lines total.
- Stack: Vite, WebLLM (LLM on the user's GPU in the browser), Whisper and Kokoro in the browser **(README only for Whisper and Kokoro, not traced)**, and a three.js "TalkingHead" avatar. It has no server.
- Scoring: one prompt asks the model for `overall` 0-100, five axes (technical, communication, STAR, problem, confidence) and a 0-10 score per question. Nothing cites evidence. The report shows "What you said" next to each question by position.
- Code execution: none.
- Reusable: proof that a fully in-browser, zero-server mock interview is possible with WebLLM. The quality of small in-browser models for technical grading is unknown and was not tested.

## Other projects found

### sysprog21/codetrial: the most relevant

- URL: https://github.com/sysprog21/codetrial. MIT, 244 stars, created 2026-08-19, about 2,100 commits, last commit 2026-12-17.
- Stack: one Rust binary serves the static browser app (no build step, vendored and checksum-pinned assets), mints LiveKit tokens and runs the agent. The agent uses Gemini Live for voice and vision and Gemini Flash for report scoring. It needs LiveKit Cloud and a Google AI Studio key. SQLite stores report history.
- What works, judged from code:
  - A custom browser editor with tree-sitter.
  - 151 problems with judges.
  - Test runners and a whiteboard mode.
  - Integrity checks (paste and focus) and in-browser face-presence detection.
  - Opt-in recording with replay.
  - Large browser, unit, golden and interview-behaviour test suites.
- Code execution: Python runs in Pyodide inside a Web Worker and JS runs in a Worker. Both stop on timeout with `worker.terminate()`. C, C++ and Java go to the public Compiler Explorer (godbolt.org), so that source leaves the browser. Code and test results reach the agent as structured data over the LiveKit data channel, not as screenshots.
- Scoring:
  - The report schema scores each phase with `propertyOrdering: ["phase","evidence","score"]`. Evidence is "the candidate's own words, code or test run … quoted or pointed to; null when nothing shows it". The overall `codingScore` and `communicationScore` are 0-100, and `communicationScore` must be null when communication evidence is insufficient.
  - `report/judgment_rules.rs` lists phrases that reject personality and delivery judgements, and asks the model to repair them.
  - `agent/evidence.rs` keeps a deterministic, replayable ledger of facts (code digests, node kinds, test states, turns) tagged with provenance. It stores hashes and counts, not raw code.
- Problem-bank caveat: the problems rewrite LeetCode problems, and each one's `source` field cites the LeetCode number (for example "19. Remove Nth Node From End of List"). Check the provenance before reusing the bank.
- Reusable: the in-browser Pyodide and Worker runner design, evidence-before-score ordering, the null-when-unassessed rule, the judgement-phrase lint and the evidence-ledger concept. Reusing code directly is harder because of Rust and the single-vendor (Gemini plus LiveKit Cloud) coupling.

### IliaLarchenko/Interviewer

- URL: https://github.com/IliaLarchenko/Interviewer. Apache-2.0, 127 stars, last commit 2024-08-17 (inactive). Python and Gradio, with OpenAI-compatible LLM, STT and TTS. Also runs as a Hugging Face Space.
- What works: a coding, SQL and ML interview chat with a `gr.Code` box. Grading is one LLM call over the transcript. It does not run code.
- Reusable: `tests/candidate.py`, `tests/grader.py` and `tests/testing_prompts.py`. They form an automated evaluation of the interviewer. An LLM plays a candidate (including "a very bad developer"), and a second LLM grades the interviewer against about 30 yes/no criteria, such as "problem statement doesn't leak the solution", "interviewer didn't give unnecessary hints" and "interviewer found the candidate's mistakes". This is a ready template for testing our own interviewer prompts.

### 1146345502/aural-oss

- URL: https://github.com/1146345502/aural-oss. MIT, 242 stars, last commit 2026-10-14. Next.js 16, tRPC, Supabase, multiple LLM providers, Monaco, a whiteboard and anti-cheating hooks.
- It is a general AI interviewer for hiring and for user research, not coding-specific. Monaco shows and edits code, but nothing runs it.
- Scoring: an LLM summary with a 1-10 score and reasoning per criterion, plus "notableQuotes". Quotes are not linked to transcript positions or checked. Includes a lenient JSON repair parser (`src/lib/ai/extract-json.ts`).
- Reusable: the product shape for the later hiring mode (the interviewer designs an interview, then shares a link).

### xgwangdl/AI-Interview

- URL: https://github.com/xgwangdl/AI-Interview. Apache-2.0, 271 stars, last commit 2026-11-20. Java 21, Spring Boot, Spring AI, Vue. Chinese-language UI.
- Code execution: `coding/CodeRunnerService.java` runs `docker run --rm --network none --memory N --memory-swap N --cpus 0.5 --pids-limit 64 --read-only --tmpfs /tmp`. It sets separate compile and run timeouts inside the container and `ulimit -f`, and runs `docker kill` on an overall timeout.
- Scoring: `CodeJudgeService` uses tests for coding, in-memory SQLite result comparison for SQL, deterministic comparison for fill-in-the-blank and multiple choice, and the LLM only for short answers. Interview evaluation evidence is `Evidence(dimension, quote, startSeconds, endSeconds)`, anchored to the video recording.
- Reusable: the Docker flag set and the "deterministic first, LLM last" grading split.

### JatinRawal30/Cognify-AI

- URL: https://github.com/JatinRawal30/Cognify-AI. MIT, 4 stars, last commit 2026-12-14. React and Vite client, Node and Socket.IO server, MongoDB.
- Code execution: `execution.sandbox.js` runs `docker run --network=none --memory=256m --memory-swap=256m --pids-limit=50 --read-only --user 65534:65534 --cap-drop ALL` with an inner `timeout -s KILL`. "Run" uses public tests and shows actual output. "Submit" adds hidden tests and shows only pass or fail for them. Supports Python, JS, Java, C and C++. `server/docs/execution.md` documents the security model.
- Interviewer: proactive hints driven by a "struggle score" built from heuristics and a small-model snapshot loop (failed-run streaks, pastes, tab switches). A feedback loop scores each hint +1/0/-1 by whether progress followed within 3 minutes.
- Scoring: the end-of-interview LLM prompt receives public and hidden test counts, hint timeline, run history and code, and returns a rating of Strong Pass, Pass, Borderline or Fail. It does not cite evidence.
- Reusable: the public versus hidden test split, the Docker flags, and the idea of logging hint level as an input to scoring.

### nishant-Tiwari24/cracked

- URL: https://github.com/nishant-Tiwari24/cracked. MIT, 391 stars, last commit 2026-11-14. Agent skills (Markdown) for Claude Code, Codex, Cursor and others. It is not a web app.
- Code execution: the skill tells the agent to run the candidate's code on the user's machine. `oa-sim/RUNNER.md` describes differential random testing: candidate code against a reference and a brute-force solution, with a seeded generator, up to 20,000 inputs, and a check that the reference agrees with brute force before grading.
- Scoring: `mock-interview/RUBRIC.md` defines anchored 0-10 bands for six dimensions and a weighted overall (Problem Solving 30%, Correctness 20%, Communication 20%, Code Quality 10%, Complexity 10%, Speed 10%). It also sets hard caps: a level-4 hint caps the verdict at Lean No Hire, and failing core cases caps it at No Hire. Correctness must come from the executed run.
- Has an `evals/` folder with LLM-graded cases.
- Reusable: the rubric text, the hint ladder with caps, and the differential-testing procedure.

### guicheffer/trio-interview

- URL: https://github.com/guicheffer/trio-interview. **AGPL-3.0**, 3 stars, last commit 2026-12-14.
- A live, human-run coding interview in which the candidate uses an AI coding assistant (Claude Code, OpenCode, Pi). Monaco, xterm.js and node-pty, served from the interviewer's own machine through a tunnel.
- Sandbox: Claude Code's own sandbox, or `sandbox-exec` on macOS. The code says the Linux `bubblewrap` path is not implemented, so the interview will not start there without it.
- Scoring: a human judges, helped by an `evaluate-candidate` Claude Code skill over the exported session.
- Relevance: a different philosophy for the later hiring phase, in which candidates may use AI and the evaluation covers how they use it. The AGPL licence means copying code would make our server code AGPL.

### Low-value or stale entries

- **adrianhajdin/ai_mock_interviews**: 577 stars, no licence, last commit 2025-03-29. A YouTube tutorial app: Vapi voice, Firebase, and Gemini `generateObject` with five fixed categories, including "Cultural Fit". No evidence and no code. Without a licence it is not legally reusable.
- **Tameyer41/liftoff**: 1,535 stars, MIT, last commit 2023-06-07. Records video, transcribes with Whisper-1 and gives GPT-3.5 feedback on behavioral answers. Stale, and not technical.
- **Sailnagale/OpenMock-Interview-Platform**: 0 stars, no licence. A student project that commits user data (`db_data/users/...`) and zip archives. The LLM judges code with a default score of 50 on error.
- **LingyiChen-AI/JadeAI**: 2,051 stars, Apache-2.0. A local-first resume builder with a mock interviewer. Seen in search only, **not inspected**.
- Many other small repos turned up in the `ai-interviewer` and `mock-interview` topics (Forkfield/grillkit, ccd97/SystemDesign.ai, penacristian/interview-agents, kirilxd/swe-interview-coach and others). **None was inspected.**

## Reusable building blocks

### Code execution sandboxes

| Block | Licence | Stars / activity | Notes |
|---|---|---|---|
| [Pyodide](https://github.com/pyodide/pyodide) | MPL-2.0 | 15.0k, active | CPython in WebAssembly, run in a Web Worker and terminated on timeout. No server sandbox needed. Python only. Proven by codetrial. |
| Browser Web Worker (JS) | n/a | n/a | Fine for JS and TS. `worker.terminate()` enforces the timeout. |
| Hardened `docker run` | n/a | n/a | `--network none --read-only --cap-drop ALL --user 65534 --pids-limit --memory=--memory-swap` plus an inner `timeout -s KILL`. Shares the host kernel, so it is weaker than gVisor. Used by Cognify and xgwangdl. |
| [gVisor](https://github.com/gvisor/gvisor) (`runsc`) | Apache-2.0 | 20.3k, active | Drop-in OCI runtime that adds a user-space kernel under Docker. A cheap upgrade from plain Docker. |
| [nsjail](https://github.com/google/nsjail) | Apache-2.0 | 4.2k, active | Namespaces, seccomp and cgroups. No Docker needed per run. |
| [isolate](https://github.com/ioi/isolate) | GPL-2.0 (API reports NOASSERTION; **unverified**) | 1.5k, active | The IOI contest sandbox. Used inside both Judge0 and Piston. |
| [Judge0](https://github.com/judge0/judge0) | GPL-3.0 | 4.5k, active | Full judge API, 60+ languages. Needs a privileged container. Has had sandbox-escape CVEs (CVE-2024-28185, CVE-2024-28189). GPL matters if we modify and distribute it. |
| [Piston](https://github.com/engineer-man/piston) | MIT | 2.9k, last push 2026-07-31 | Self-hosting needs `--privileged` and cgroup v2. Since 2026-02-15 the public API is key-only for qualifying non-commercial educational projects and excludes individual and portfolio projects, so we would self-host. |
| [go-judge](https://github.com/criyle/go-judge) | MIT | 647, active | A lighter judge daemon. **Not inspected.** |
| [DMOJ judge-server](https://github.com/DMOJ/judge-server) | AGPL-3.0 | 984, active | Contest judge. AGPL. **Not inspected.** |
| [Firecracker](https://github.com/firecracker-microvm/firecracker) | Apache-2.0 | 38.6k, active | microVM isolation. The heavy, strong option for real hiring at scale. |
| [E2B](https://github.com/e2b-dev/E2B) | Apache-2.0 (SDK) | 15.3k, active | Firecracker sandboxes as a service. Self-hosting is possible but heavy **(README knowledge, unverified for 2026)**. |
| [Compiler Explorer](https://github.com/compiler-explorer/compiler-explorer) | BSD-2-Clause | 19.2k, active | codetrial uses the public godbolt.org service to run C, C++ and Java. Code leaves the browser, and we would rely on a third-party service. |
| [bubblewrap](https://github.com/containers/bubblewrap) | LGPL-2.0+ (API reports NOASSERTION) | 9.9k | Process sandbox on Linux. trio-interview names it as its missing Linux path. |

### Browser code editors and terminal

| Block | Licence | Notes |
|---|---|---|
| [Monaco](https://github.com/microsoft/monaco-editor) plus `@monaco-editor/react` | MIT | 47k stars. Used by OpenMock, Aural, trio-interview and Cognify. Heavy bundle and no SSR, so every project loads it dynamically. |
| CodeMirror 6 | MIT | Lighter and mobile-friendly. Development moved to code.haverbeke.berlin in April 2026 (`codemirror/dev` and the per-package GitHub repos are archived). npm packages are still the install path. |
| tree-sitter (WASM) | MIT | codetrial parses candidate code in the browser for structural facts (loops, data structures, signature changes). Useful for deterministic evidence. |
| [xterm.js](https://github.com/xtermjs/xterm.js) | MIT | Terminal in the browser (trio-interview). Only needed if we expose a shell. |
| [Yjs](https://github.com/yjs/yjs) | MIT (API reports NOASSERTION) | CRDT for live shared editing, needed only when a human interviewer joins in the hiring phase. |

### Voice and LLM plumbing (only if voice is in scope)

| Block | Licence | Notes |
|---|---|---|
| [LiveKit Agents](https://github.com/livekit/agents) | Apache-2.0 | Used by DeepInterview, codetrial and the ildrm plan. Can self-host the LiveKit server. |
| [Pipecat](https://github.com/pipecat-ai/pipecat) | BSD-2-Clause | Alternative voice-agent framework. **Not inspected.** |
| [Whisper](https://github.com/openai/whisper) | MIT | Local speech-to-text. |
| [WebLLM](https://github.com/mlc-ai/web-llm) | Apache-2.0 | LLM in the browser (Algorithmic-Hunter). Not tested for grading quality. |

## Method and limits

- Discovery used GitHub search (name, topic `ai-interviewer`, topic `mock-interview` and keyword queries) and two web searches. Searches carried no personal or project details.
- 14 repositories were shallow-cloned into a temporary scratch folder outside the project and read with grep and targeted file reads. Nothing was installed, built or run. "Works" means the code path exists and is wired up. No run was observed.
- Stars and dates change daily. The figures are from 2026-12-17.
- Not verified: the SPDX licences that the GitHub API reports as NOASSERTION (isolate, Yjs, bubblewrap), the current E2B self-host story, the browser Whisper and Kokoro wiring in Algorithmic-Hunter, and whether dharbuzov/openmock is the "OpenMock" that was meant.
