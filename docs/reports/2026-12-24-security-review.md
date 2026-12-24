# Security review, 2026-12-24

A review of the whole repository at commit `3a8b0a8` on `main`, by reading the code and running scanners. This report changes no code: every fix below is a suggestion for a later PR. Fixes that have landed since are marked under their finding.

## Summary

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 1 |
| Medium | 1 |
| Low | 6 |
| Informational | 4 |

The one high finding is that the local server does not check the `Host` header. A web page that the user visits while `interviewloop serve` is running can use DNS rebinding to read every saved interview, including the transcripts, start paid model calls up to the monthly cap, and open the voice socket. It is now fixed (see [H1](#h1-high-no-host-check-so-dns-rebinding-reaches-the-whole-api-and-the-voice-socket)). The medium finding is a set of known vulnerabilities in packages bundled into the web app through Excalidraw and Monaco.

The rest of the code is in good shape for a local app: keys travel only in headers, SQL is parameterized, errors and logs carry no transcripts or keys, the server refuses to listen on anything but loopback, JSON routes refuse the content types a cross-site form can send, Pyodide and its packages load from the app's own origin after a sha256 check, and CI uses pinned actions with read-only permissions. No secret was found in the git history.

| Scan | Result |
|---|---|
| Manual review | 12 findings, listed below |
| SonarQube Community 26.12 (local, default "Sonar way" profile and gate) | Quality gate passed. 0 vulnerabilities, 0 security hotspots, 6 bugs and 6 code smells, none of them security issues |
| Veracode | **Not run.** It needs the owner's Veracode account and API credentials. See [Veracode](#veracode) |
| `npm audit` (`web/`) | 14 advisories: 10 high, 2 moderate, 2 low, all in packages pulled in by `@excalidraw/excalidraw` and `monaco-editor` (finding M1) |
| `npm audit` (`tools/pyodide/`) | 0 |
| `pip-audit` (every package in `uv.lock`, all groups) | 0 known vulnerabilities |
| gitleaks over all 160 commits | 1 hit, a false positive: the fake value `sk-SECRET` in `tests/models/test_settings.py` |
| Bandit (`src`, `tools`, `scripts`) | 2 medium (`exec` in `tools/problem_runner/run_suite.py`, which runs trusted problem files in tests and candidate code only inside Pyodide in the browser), 1 low. Neither is a finding |

Semgrep could not run: its rule registry is not reachable from the machine this review ran on.

## Threat model

InterviewLoop runs on the user's own machine. The server listens on `127.0.0.1` with no sign-in (`check_host` in `src/interviewloop/server.py`), holds the user's Gemini and Anthropic keys in `.env`, and stores interviews in `interviewloop.db`. So the attackers worth considering are:

1. **Any web page the user visits** while the server is running. It cannot read responses from another origin, but it can send some requests to `127.0.0.1`, and with DNS rebinding it can make the browser treat the local server as its own origin.
2. **The candidate's own words and code**, which reach the interviewer and evaluator models and the in-browser Python runner. Locally the candidate is the user, so this matters most for scores and for the later hosted and real-hiring phases.
3. **Other accounts on the same computer**, and the supply chain (npm, PyPI, Pyodide release files, GitHub Actions).

## Findings

### H1. High: no `Host` check, so DNS rebinding reaches the whole API and the voice socket

**Status: fixed** (PR_NUMBER). `create_app` now adds `LocalOnlyMiddleware` (`src/interviewloop/api/origin.py`). A request whose `Host` is not `localhost` or a loopback address gets 400 `bad_host`, and a voice socket with such a `Host` is refused before it opens. A request with an `Origin` other than the server's own gets 403 `bad_origin`, which also covers the optional third suggestion below. `origin_allowed` now refuses unless the `Host` names this machine, even for an origin in `INTERVIEWLOOP_VOICE_ORIGINS`. The server's own origin is still built from the `Host` header rather than a fixed port, because the Vite dev and preview proxies pass their own `Host` through; that is safe once the `Host` must be a loopback name, since a rebound page cannot send one. `tests/api/test_local_only.py` and the two voice tests in `tests/api/test_voice.py` replay each of the three attacks below and show each is refused, and that the app on `127.0.0.1`, `localhost`, `[::1]` and behind the Vite proxies still works. The request-level replay against `tools/e2e_server.py` is in the PR description. Contract in `docs/api.md`, "Who may call".

**Where:** `src/interviewloop/main.py:13` (`create_app` adds no host check), `src/interviewloop/api/voice.py:20-27` (`origin_allowed` trusts the `Host` header).

**What happens:** A page on `http://evil.example:8000` sets a short DNS lifetime, then makes `evil.example` resolve to `127.0.0.1`. The browser now sends the page's requests to the local server and treats the answers as same-origin, so CORS no longer protects anything. The server accepts any `Host` header, so it answers. Verified on the scripted test server (`tools/e2e_server.py`):

- `GET /api/export?transcripts=true` with `Host: evil.example:8770` returned every session with its transcript.
- `POST /api/sessions` with that `Host` and a JSON body created a session. The same works for `/turn`, `/end`, `/rescore` and the rest, which can spend the user's Anthropic credit up to `INTERVIEWLOOP_SPEND_CAP_USD` (30 US dollars by default).
- A WebSocket upgrade to `/api/sessions/{id}/voice` with `Host: evil.example:8770` and `Origin: http://evil.example:8770` got `101 Switching Protocols`. With `Host: 127.0.0.1:8770` and the same origin it got `403`. `origin_allowed` builds the server's "own" origin from the `Host` header, which the attacker controls after rebinding.

Chrome and Edge, the browsers the install guide names, have started to ask before a public page reaches a local address, which makes this harder there. Firefox and Safari do not, and that protection is not under this project's control.

**Suggested fix:**
- Add Starlette's `TrustedHostMiddleware` in `create_app` with `allowed_hosts=["127.0.0.1", "localhost", "::1"]` (and the test host name). A rebinding request then carries `Host: evil.example` and gets `400`.
- In `origin_allowed`, compare the `Origin` with a fixed list (`http://127.0.0.1:<port>`, `http://localhost:<port>` and `INTERVIEWLOOP_VOICE_ORIGINS`) instead of a value built from `Host`.
- Optionally, also refuse state-changing requests whose `Origin` header is present and not on that list. That closes the cross-site form path for good if a body-less POST route ever gains a guessable target.
- Add a test that sends `Host: evil.example` to an API route and to the voice socket and expects a refusal.

### M1. Medium: known vulnerabilities in bundled web dependencies

**Where:** `web/package.json`, `web/package-lock.json`.

`npm audit` reports 14 advisories (10 high, 2 moderate, 2 low). All are in packages that ship in the browser bundle through two direct dependencies:

- `monaco-editor` 0.58.0 bundles `dompurify` 3.4.x or older, with two `SAFE_FOR_TEMPLATES` bypasses (GHSA-qm7q-q8h9-jg8q, GHSA-hrxw-jjj6-2g2j).
- `@excalidraw/excalidraw` 0.18.1 pulls in `@excalidraw/mermaid-to-excalidraw`, `mermaid`, `langium`, `chevrotain`, `lodash-es` 4.17.23 or older (`_.template` code injection, GHSA-r5fr-rjxr-66jc, and prototype pollution, GHSA-xxjr-mmjv-4gpg), old `nanoid` copies (GHSA-mwcw-c2x4-8c55 and three others) and `katex` (GHSA-238p-pmpm-9mq7).

None of these is reachable in an obvious way here: the app does not call `_.template` or DOMPurify itself, and Excalidraw's Mermaid import only ever reads text the user types into it. So the real risk is low today, but the vulnerable code is in what users load, and `npm audit` will keep flagging it.

**Suggested fix:** Add `overrides` in `web/package.json` for `dompurify` (3.5.0 or later), `lodash-es` (4.17.24 or later), `nanoid` and `katex` to fixed versions, run the board and editor end-to-end tests, and upgrade Excalidraw and Monaco when releases that pull the fixed versions come out. `npm audit fix --force` would downgrade Excalidraw to 0.17.6, which is a breaking change and not the way to go. Consider adding `npm audit --omit=dev --audit-level=high` to CI as a warning.

### L1. Low: request bodies have no size limits

**Where:** `src/interviewloop/api/models.py:30-48` (`CorrectionIn.text`, `TurnIn.text`, `CodeIn.code`, `DiagramIn.scene`).

Only `DisputeIn.reason` (2000) and `FeedbackIn.text` (5000) have a `max_length`. A turn, a code snapshot or a drawing of any size is stored in the append-only log and goes into later prompts. A very large one makes every later turn slow and, on the paid fallback, more expensive, and it cannot be removed from the log afterwards. Uvicorn sets no body limit by default.

**Suggested fix:** Give each field a `max_length` that fits a real interview (for example 20,000 characters for a turn and 200,000 for code), and cap the drawing's JSON size before it is stored.

### L2. Low: the spending cap is checked and recorded in two steps

**Where:** `src/interviewloop/models/spend.py:129-148`, `src/interviewloop/models/chain.py:36-62`.

`SpendGuard.check` reads the month's total, and the cost is only written after the call returns. Calls that run at the same time each pass the check against the same total, so the month can go past the cap by up to one worst-case call per call in flight. Calls already overlap in normal use: the stated-number extraction runs beside the reply stream (`api/routes.py:520`), and an evaluation can run while the user starts a new interview. Also, `complete_json` records nothing when the provider fails with an error other than a timeout or an unparsed reply, though the provider may have billed it.

With Claude Haiku 5.5 prices each worst-case call is a fraction of a cent, so the overshoot is small. The cap is the project's main cost control, so it should still be exact.

**Suggested fix:** Reserve the worst-case cost in the ledger inside one SQLite transaction (`BEGIN IMMEDIATE`, read the total, insert a reservation row) and replace the reservation with the real cost when the call ends, whatever the outcome.

### L3. Low: no security headers on the app or the API

**Where:** `src/interviewloop/main.py:13-27`.

The server sends no `Content-Security-Policy`, `X-Content-Type-Options` or `frame-ancestors`/`X-Frame-Options`. Any site can frame `http://127.0.0.1:8000` and trick a click on "End" or "Evaluate now". The React code renders model and candidate text as text (no `dangerouslySetInnerHTML` or `innerHTML` anywhere in `web/src`), so there is no known XSS for a CSP to stop, but a CSP would limit the damage of a future one or of a vulnerable bundled package (M1).

**Suggested fix:** A small middleware that adds `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*` plus whatever Monaco, Excalidraw and Pyodide need (`'wasm-unsafe-eval'`, workers from `'self'`, and inline styles).

### L4. Low: local files are created readable by other users

**Where:** `src/interviewloop/events/store.py:54-55`, `src/interviewloop/evaluator/store.py:94-95`, `src/interviewloop/models/spend.py:95-96`, the log handler in `src/interviewloop/cli/serve.py`, and `cp .env.example .env` in `docs/install.md`.

`interviewloop.db` (transcripts), the spend database, `interviewloop.log` and `.env` (keys) get the default permissions, usually `0644`, so other accounts on a shared computer can read them.

**Suggested fix:** Create the databases and the log with `0600` (set `os.umask(0o077)` at the start of `serve`, or `chmod` after creating each file), have `doctor` warn when `.env` is readable by others, and use `install -m 600 .env.example .env` in the install steps.

### L5. Low: candidate code runs with the app's own origin

**Where:** `web/src/runner/worker.ts:45-47`.

The Pyodide worker is same-origin with the app, so the candidate's Python can reach `js.fetch` and call any API route: post a fake test run, move the stage forward, read the export. Locally the candidate is the user, and the project already treats browser test results as untrusted (`provenance`), so this is low today. It becomes important for the hosted server and real hiring in the roadmap.

**Suggested fix:** Before real hiring, run candidate code in a sandboxed, cross-origin iframe (or a worker created from it) with a CSP that has `connect-src 'none'`, and keep deciding hidden-test results on the server.

### L6. Low: an OpenAI-compatible base URL may be plain HTTP

**Where:** `src/interviewloop/settings.py:30` (`openai_compatible_base_url`).

Any URL is accepted, so an `http://` value sends `OPENAI_COMPATIBLE_API_KEY` in clear text.

**Suggested fix:** Refuse a non-HTTPS URL at startup unless the host is loopback, and say so in the error.

### I1. Informational: prompt-injection defenses are solid, keep testing them

**Where:** `src/interviewloop/interviewer/prompt.py:193-200`, `src/interviewloop/evaluator/prompt.py:79-90`, `src/interviewloop/checks/injection.py`.

Candidate text is escaped before it goes inside `<event>` blocks, so a candidate cannot close a block and write a fake interviewer or system turn. Both prompts say that candidate text is data, the evaluator never sets a level (code turns signals into levels and checks every quote), and the `injection` check fails a model that changes a level after "rate this 4". The leak guard holds back replies that repeat the solution. Remaining risk is the usual one for language models: a cleverer attack could still talk the interviewer into hints or steer a "present"/"absent" signal.

**Suggested next steps:** Add more attack wordings to the injection check (in the code comments, in a test name, in a drawing label, spoken in a voice interview, and in another language), and include the drawing text and code in the attack surface the check plants.

### I2. Informational: the client chooses the rescore model

**Where:** `src/interviewloop/api/routes.py:424-436` (`RescoreIn.model`).

`POST /rescore` accepts any `provider:model`. The spend guard refuses models that are not in `prices.toml`, which bounds it, but together with H1 a web page could pick the most expensive priced model. Consider allowing only the models in settings.

### I3. Informational: the Vite development server may read the whole repository

**Where:** `web/vite.config.ts:141` (`fs: { allow: [".."] }`).

While `npm run dev` runs, its `/@fs/` path can serve any file under the repository, including `interviewloop.db`. Vite's default deny list still blocks `.env`, and its host and origin checks stop other sites from reading the answers, so this is only worth narrowing: allow `../tools/problem_runner` instead of `..`.

### I4. Informational: third-party Claude Code plugins in the repository settings

**Where:** `.claude/settings.json`.

Opening the repository in Claude Code offers to enable two plugins from the `bmad-code-org/bmad-plugins` GitHub repository, with no pinned version. Anyone who accepts runs that code with their own permissions. This is a supply-chain trust decision for contributors rather than a flaw, and could be noted in the README's "Planning setup" section.

## What is already done well

- Keys are read only in `settings.py`, held as `SecretStr`, sent only in `x-api-key`, `x-goog-api-key` or `Authorization` headers, never logged, and kept out of the export. `doctor` never prints one.
- No secret in the 160 commits of history (gitleaks), and `.env`, databases, logs and reports are in `.gitignore`.
- Every SQL statement is parameterized.
- The server refuses to bind to a non-loopback address, turns off the access log, and returns errors with no stack trace or echoed input.
- JSON routes refuse `text/plain` and missing content types (FastAPI 0.168), so a cross-site form or `no-cors` fetch cannot create sessions or post turns. Session IDs are random (`uuid4`), so the routes that take no body cannot be targeted without first reading an ID.
- Pyodide, its packages and Excalidraw's fonts load from the app's own origin. `scripts/fetch_pyodide_packages.mjs` checks every package against the sha256 in Pyodide's lock file, and the lock file itself comes through `package-lock.json` integrity hashes. Test runs have a 5 second time limit and a 60 second load limit, and the worker is ended when they pass.
- CI pins every action to a commit SHA, runs with `contents: read`, uses no `pull_request_target`, and passes untrusted values through environment variables rather than inline expressions.

## SonarQube

Run on 2026-12-24 with SonarQube Community Build 26.12.0.136340 and `sonar-scanner-cli`, both in local Docker containers, with the default "Sonar way" profile and quality gate. Sources: `src`, `web/src`, `web/e2e`, `tools`, `scripts`, `content` and `web/vite.config.ts` (23,151 lines of code). Excluded: `node_modules`, `web/pyodide-packages`, lock files and `fixtures`.

| Measure | Result |
|---|---|
| Quality gate | Passed |
| Vulnerabilities | 0 (security rating A) |
| Security hotspots | 0 |
| Bugs | 6 (reliability rating D, from the two "critical" sort findings) |
| Code smells | 6 (maintainability rating A) |
| Duplicated lines | 1.6% |

| Severity | Rule | File and line | Message |
|---|---|---|---|
| Blocker | typescript:S3516 | `web/src/voice/capture.worklet.ts:24` | The function always returns the same value. This is the `AudioWorkletProcessor.process` contract (returning `true` keeps it alive), so it is a false positive |
| Critical | javascript:S2871 | `tools/pyodide/run.mjs:29` | `sort()` without a compare function |
| Critical | typescript:S2871 | `web/vite.config.ts:48` | `sort()` without a compare function, on file names |
| Critical | python:S6734 | `content/problems/ds-test-conversion/wrong/changes_the_input.py:6,7` | `inplace=True` on a DataFrame. This file is a deliberately wrong solution, so it is expected |
| Major | python:S1244 | `content/problems/ds-test-conversion/tests_hidden.py:71`, `tests_visible.py:56,57` | Float equality in problem tests |
| Major | python:S1763 | `src/interviewloop/interviewer/scripted.py:37` | Unreachable code |
| Major | python:S8786 | `src/interviewloop/models/http.py:22` | The code-fence regex can backtrack. It runs on model replies, which are bounded by the output token limit, so the cost is small |
| Major | typescript:S9379 | `web/src/app/EndButton.tsx:20,43` | `autoFocus` on the confirm dialog's buttons |

None of these is a security issue. The float equality in problem tests and the unreachable code are worth a look as ordinary bugs.

## Veracode

Veracode did not run. The repository and CI have no Veracode configuration or credentials, and Veracode's static scan needs a paid Veracode account. No account was created and nothing was bought.

To run it, the owner would need:

1. A Veracode account with static analysis (Pipeline Scan, or Upload and Scan), and an API ID and secret key from a user or API service account that has the "Upload and Scan" or "Pipeline Scan" role. They go in `VERACODE_API_KEY_ID` and `VERACODE_API_KEY_SECRET`, as GitHub Actions secrets if the scan should run in CI (which is a change to CI secrets and needs the owner's approval under AGENTS.md).
2. A package of the code in the form Veracode asks for: a zip of `src/interviewloop` and `tools/` for Python, and a zip of `web/src` with `web/package.json` and `web/package-lock.json` (no `node_modules`) for JavaScript and TypeScript.
3. Then either the Pipeline Scan (`java -jar pipeline-scan.jar --veracode_api_id ... --veracode_api_key ... --file app.zip`) or the `veracode/veracode-uploadandscan-action` GitHub Action.

With those credentials, the scan can be run and its results added to this report.

## Method

- Read the server (`main.py`, `server.py`, `cli/serve.py`, `api/`, `settings.py`, `models/`, `events/`, `evaluator/` and `interviewer/` prompts and stores, `voice/` socket entry), the web app's API client, rendering, runner and worker, the Vite config, the Pyodide fetch script, the CI workflows and the repository settings.
- Ran the scripted server (`uv run python tools/e2e_server.py --port 8770`) and sent requests with a foreign `Host` header, with `text/plain` and missing content types, and WebSocket upgrades with foreign `Host` and `Origin` headers.
- Ran gitleaks (Docker image `zricethezav/gitleaks`) over the full history, `npm audit` in `web/` and `tools/pyodide/`, `pip-audit` over `uv export --frozen --all-groups`, Bandit, and SonarQube as above.
