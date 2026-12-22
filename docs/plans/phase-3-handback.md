# Phase 3 hand-back

The builder had no keys (A3), so every box below needs a real key, the owner's own session or a tester. This file lists each one with its command and its pass bar, in the order the plan's R section gives, because later checks depend on earlier ones. Run them in the owner's checkout with `.env` filled in, after `uv run interviewloop doctor` says "Ready". The paid checks together stay under the 3 US dollars of A3: each script takes `--max-usd` and stops before passing it.

A box is ticked in its plan with the run, the date, the model and the sample size, or gets a fix PR. Do not lower a bar to pass.

## 1. F5: interviewer faults ([phase-2-conversation-flow.md](phase-2-conversation-flow.md))

- **Live:** replay the owner's seq 5, 36 and 58, the turns that failed, 5 times each, before and after F5, and count replies that rate the answer, answer their own question or add a requirement the problem lacks. Fail if any self-answer or added requirement remains. There is no script for this: the session is in the owner's own database. Start a session of the same problem, send the candidate turns up to each failing one through `POST /api/sessions/{id}/turn` with `uv run interviewloop serve` running, read the reply, and repeat. Run it on `main` before F5's merge commit and on the branch after it for "before" and "after".
- **Result:** replies start with the question or the fact asked for. Read it from the same replies.
- **Perf:** as F2. Median reply start over 10 turns, paced 13 s apart on `gemini-3.1-flash-lite`. Fail above 8 s, or more than 2 s over the baseline of 1.15 s on main. `uv run python tools/live_checks/reply_speed.py --max-usd 0.30` times Haiku through the real server.

## 2. V1: the speech layer

```sh
uv run python tools/live_checks/speech.py --max-usd 0.50 --runs 3
```

- **Hand-back:** pass if 45 of 45 lines are read as written and none is answered, checked by transcribing the audio.
- **Result:** the script prints interim delay, final delay, time to first audio and the lines that did not match.
- **Perf:** median first audio under 1 s, median final text within 1.5 s of speech ending.
- Uses `GEMINI_API_KEY`. On the free tier this costs nothing.

## 3. V3: the listener (paid)

```sh
uv run python tools/live_checks/listener.py --max-usd 0.50 --runs 3
```

- **Hand-back:** on `claude-haiku-5-5`, pass if no candidate without a drift is cut in on, every drift is asked about within 3 checks of its label, and `finished` matches 34 of 40.
- **Result:** one line per candidate with the flags and where the ladder would ask and cut in.
- **Perf:** median call under 1.5 s. Cost of a 55 minute interview, from the measured tokens, under 15 cents.

## 4. V6: spoken interviews in the browser

- **Hand-back:** end of speech to the first sound of the reply, on real keys, with recorded audio fed to Chrome as the microphone (`--use-fake-device-for-media-stream --use-file-for-fake-audio-capture=FILE.wav`). Pass if the median is under 3.5 s and 9 in 10 are under 5 s, over 20 turns. The page marks each line it plays with the performance marks `voice-say-N` and `voice-play-N`, and `web/e2e/real-voice.spec.ts` shows how to drive it. There is no ready-made script for the real-key timing: adapt that test to a real server (`uv run interviewloop serve`) and a recording of 20 spoken turns, and measure from the end of each spoken turn in the recording to its `voice-play-N` mark.
- **Live (owner):** one design interview with headphones and one on speakers. Note every false talk-over, echo and wrong interruption.

## 5. V8: the evaluator on spoken text (paid)

```sh
uv run interviewloop check --model anthropic:claude-haiku-5-5 --fixtures fixtures/spoken --yes-spend
```

- **Hand-back:** the six checks of `docs/scope.md`, with its bars, on the six spoken sessions.
- **Result:** commit the report it writes to `check-runs/<run-id>/report.md`, as the Phase 1 reports were.

## 6. I1: the local install

- **Result:** a new machine goes from clone to a spoken interview with only the README.
- **Live (owner):** one tester follows the README and `docs/install.md` alone, on Linux or macOS, with their own keys. Note where they got stuck.
- **Perf:** note the minutes from the clone to the first interview on that machine. In the builder's container, with warm package caches, the install steps took 13 s, which is not a new machine.

## Built on a guess

- **Paid speech prices.** Google's pricing page listed neither `gemini-transcribe-live-1` nor `gemini-3.8-live` on 2026-12-21, so the paid prices in `models/prices.toml` are a guess, and audio is counted as 25 tokens a second (`docs/speech.md`). They matter only with `INTERVIEWLOOP_SPEECH_PAID=true`. Check them against the page and against a real bill.
- **Free limits of the live models.** Not published. The prototype saw no refusal in a day.
- **Hint offers in a spoken interview.** The conductor asks the interviewer whether to offer a hint every 30 s of quiet (`docs/voice.md`). The interval was chosen, not measured.
- **The clock's end.** A spoken interview's end is taken 1 s early so the last words heard are written first. Chosen, not measured.
- **One voice connection per server.** Every spoken session on a server shares it, so one session should speak at a time. Fine for one person on their own machine.
- **No spoken greeting.** The interviewer does not speak first, so the candidate starts. V6 notes it.
- **Key checks in `doctor`.** A refused key is an answer of 401 or 403, or Gemini's 400 with `API_KEY_INVALID`. Both providers refused a made-up key this way on 2026-12-21. A real key that is accepted was not tried.
