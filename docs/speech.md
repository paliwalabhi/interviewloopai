# Speech

Spoken interviews need two speech jobs: speech to text, to hear the candidate, and a voice, to read the interviewer's lines aloud. Both sit behind our own interfaces in `src/interviewloop/speech/`, and no vendor is named outside that folder and the settings. The plan is [plans/phase-3.md](plans/phase-3.md), V1.

Audio is never stored. The transcript is the record.

## Interfaces

`speech/base.py`:

| Name | What it is |
|---|---|
| `SpeechToText.open(vocabulary)` | An async context manager. Yields a `Transcription` for one interview |
| `Transcription.send(pcm)` | 16 kHz mono signed 16-bit little-endian audio, in any chunk size (the browser sends 100 ms) |
| `Transcription.events()` | `SpeechStarted`, `Interim(text)`, `Final(text)`, `SpeechStopped`, `Closing(ms_left)` |
| `Voice.speak(text)` | 24 kHz mono signed 16-bit little-endian audio of exactly that text |
| `Voice.aclose()` | Closes the voice's connection, if it has one, and closes its meter. The next line opens a new connection |
| `SpeechToText.meter`, `Voice.meter` | The `SpeechMeter` that counts its use against the spending cap ("Spending" below), or `None` for a part that can cost nothing |

`Interim` is optional, because a local engine (L1) sends none. Nothing may depend on it. A failure raises `SpeechUnavailable`, and the candidate types instead. `VoiceOverrun` is described below.

`speech/fake.py` holds `ScriptedSpeechToText` and `ScriptedVoice`, which play fixed events and silence with no network. The tests and the scripted server use them.

## Gemini

The Gemini adapter is three modules. Code outside them imports from `speech/gemini.py`.

| Module | What it holds |
|---|---|
| `speech/gemini_live.py` | The WebSocket connection, the server's messages and the setup exchange |
| `speech/gemini_listen.py` | `GeminiSpeechToText` |
| `speech/gemini_voice.py` | `GeminiVoice` |

All three log as `interviewloop.speech.gemini`. They talk to the Gemini Live API over a WebSocket, at `wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent`. The key goes in the `x-goog-api-key` header, never in the URL or a log line. The WebSocket library's own logger stays at warnings, because at debug level it would log the headers. The message shapes follow real messages recorded on 2026-12-21, in `tests/speech/gemini_messages.json`.

**Listening** (`GeminiSpeechToText`, model `gemini-transcribe-live-1`):
- The setup asks for text replies and transcription of the input audio in `en-US`, with the problem's `vocabulary` as `customVocabulary` (`docs/content-format.md`). Nothing happens until `setupComplete`, and no reply within 10 seconds is `SpeechUnavailable`.
- `voiceActivity` `ACTIVITY_START` and `ACTIVITY_END` become `SpeechStarted` and `SpeechStopped`, `interimInputTranscription` becomes `Interim` (each new text once), and `inputTranscription` becomes `Final`.
- **Moving connections.** The service sends `goAway` a while before it closes a connection (seen at 540 s, with 50 s left, in a 12 minute stream). That gives `Closing(ms_left)` and opens a second connection. The audio moves to it at the next pause. Audio that arrives after the pause and before the new connection is ready waits and is sent there. The old connection may still deliver its last `Final` for 2 seconds, then closes. With no pause within 40 seconds of `goAway`, the move is forced and gives `Final("[inaudible]")`, because words may have been lost.
- A connection that drops at any other time ends `events()` with `SpeechUnavailable`.

**The voice** (`GeminiVoice`, model `gemini-3.8-live`):
- A live model with audio replies, the voice "Kore", and a system instruction that it is a text to speech engine that reads every message word for word and never answers it.
- Each line is sent as `Read aloud, word for word, only the words between the quotes: "<line>"`, with double quotes in the line turned into single quotes. In the prototype, this wording stopped the model from answering any of 15 lines.
- The audio is `serverContent.modelTurn.parts[].inlineData.data`, until `turnComplete`. The connection is kept for the next line.
- **Overrun stop.** A line takes about one second for every 14 characters. Audio past `characters / 14 * 1.3 + 1` seconds is cut there, `voice overrun` is logged, and `VoiceOverrun` is raised. The connection is dropped, so the rest of that answer is never played. This catches a long answer, not a short one, and does not prove that the model never says something unchecked. Every line it is given has already passed the leak guard.
- **Silent voice.** The voice waits at most 10 seconds for each message until `generationComplete`. The model then waits about as long as the audio takes to play before `turnComplete`, so from there the limit is 10 seconds plus the length of the audio. Past it, `SpeechUnavailable` is raised.
- A line stopped early for any reason (an overrun, a timeout, a closed connection, the candidate talking over it) also drops the connection.

The live model's own transcript of what it said was often blank or cut off in the prototype, so it is not used as a check.

## Spending

Speech shares the monthly cap with the models (`docs/models.md`).

- `INTERVIEWLOOP_SPEECH_PAID` is `false` by default: speech runs on the free tier, priced at 0 in the `models` table of `prices.toml`. On the free tier Google may use the audio to improve its products, and people may listen to it.
- With `true`, the prices in the `paid_speech` table apply. On 2026-12-21 Google's pricing page did not list either model, so these are the prices of the closest Live model it listed, `gemini-3.1-flash-live-preview`. They are to be checked before a paid run.
- `SpeechMeter` records the token counts that a message's `usageMetadata` reports. When the meter is closed, audio those counts did not cover is added at 25 tokens a second.
- Listening closes its meter at the end of a connection. One voice serves every interview, so the server closes it when no spoken interview is left open, and again when the server shuts down. While another spoken interview runs, it stays open.
- `SpeechMeter.check_session(seconds, *others)` refuses a paid session whose audio, at 25 tokens a second in and out for each part, could take the month past the cap. The voice socket calls it for listening and the voice together, for the time the interview has left, before any speech connection (`docs/voice.md`). Free speech always passes.
- The check runs when a voice socket opens, also on a reconnect. It holds nothing in the ledger and does not run again while the socket is open, so an interview already running is not stopped at the cap, and interviews that start together are each checked against what is recorded so far.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | none | Needed only when a spoken interview starts |
| `INTERVIEWLOOP_SPEECH_MODEL` | `gemini:gemini-transcribe-live-1` | Speech to text |
| `INTERVIEWLOOP_VOICE_MODEL` | `gemini:gemini-3.8-live` | The voice |
| `INTERVIEWLOOP_SPEECH_PAID` | `false` | Whether speech is charged against the cap |

`speech/factory.py` builds both from `SpeechSettings`. A missing key, a provider other than `gemini`, or a model with no price is an error before any connection.

## Live check

`uv run python tools/live_checks/speech.py --max-usd 0.50 --runs 3` speaks 15 fixed lines with the voice, feeds each one's audio at real speed to speech to text, and prints the time to the first audio, the interim and final delays, and each line that was not read as written, marked `ANSWERED` when it came back longer than the line. Like every paid live check, it takes `--max-usd` and keeps its own spend ledger in `check-runs/live/`, and stops before a call could pass the limit or the app's cap (`tools/live_checks/budget.py`). It ends with `result: PASS` or `FAIL` against the bars of V1 in the Phase 3 plan. An overrun or a mismatch fails it, and the audio of that line is saved under `check-runs/live/speech-audio/`. It needs a real key, so it runs at the hand-back, not in CI.

Other live checks of spoken interviews, each with `--help`:

| Command | Checks |
|---|---|
| `tools/live_checks/long_stream.py --max-usd 0.50` | One listening stream of 12 minutes moves to a new connection and loses nothing. A missed line is reported as late, with no final, or lost, and a dropped connection is reported with its close code |
| `tools/live_checks/transcript_accuracy.py --session ID` | Word errors and terms after `fixtures/speech/script.txt` was read aloud in a spoken interview. It calls no model |
| `tools/live_checks/candidate_audio.py --max-usd 0.50`, then `web/e2e/voice-delay.spec.ts` | End of speech to the first sound of the reply. The top of the test gives the commands |
