# Voice: who has the floor

In a spoken interview the microphone stays open and there is no button to press. Code decides when the interviewer speaks. It lives in `src/interviewloop/voice/` and calls no provider and writes no event itself. The plan is [plans/phase-3.md](plans/phase-3.md), V4 and V5.

## The turn-taking core

`voice/floor.py` is pure: no I/O and no clock of its own. `step(state, input, now_ms)` takes one thing that happened and returns the new state and a list of actions. The same inputs at the same times always give the same actions. The conductor (V5) runs the actions and feeds their results back as inputs.

| Input | Meaning |
|---|---|
| `Heard(event)` | A speech event: `SpeechStarted`, `Interim`, `Final`, `SpeechStopped` or `Closing` (`docs/speech.md`) |
| `Tick()` | Time has passed. The conductor sends one about every 100 ms |
| `Judged(check, judgement)` | The listener's answer to a `Check` (`docs/interviewer.md`) |
| `ReplyReady(draft, text)` | A drafted reply. Empty text means the interviewer has nothing to add |
| `PlaybackEnded(utterance, played_ms, done)`, `TalkedOver(utterance, played_ms)` | From the browser |
| `CodeChanged()` | The candidate changed the code |
| `Ending()` | The session ends now, by the button or the clock |

| Action | Meaning |
|---|---|
| `RecordTurn(text)` | Write a candidate turn heard by speech |
| `Check(check, earlier, newest)` | Ask the listener about the newest words. One is in flight at a time |
| `Draft(draft, words)` / `DropDraft(draft)` | Draft a reply to words that may not be written yet, or throw it away |
| `Say(utterance, text, kind, log)` | Speak a line. `kind` is `reply`, `go_on`, `take_your_time`, `ask`, `cut_in` or `five_minutes`. `log` is false for "Go on", which is never written |
| `Stop(utterance)` | Stop the line playing now |
| `CommitSaid(utterance, text, kind, played_ms, done, log)` | Playback ended: write the line, cut to what the candidate heard. An `ask` or a `cut_in` is written as a probe with topic `redirect` |

The floor is `Nobody`, `CandidateSpeaking`, `Thinking(until_ms)` or `InterviewerSpeaking(utterance)`. Interim text is optional: every rule works on finals alone, because a local engine sends none.

## The rules

`voice/policy.py` holds them as constants. They are starting values, and only the drift rows were tried, on made-up text.

| Rule | Value |
|---|---|
| Listener check | After 45 new words, counting interim words already sent once, and at each final followed by 1 s of silence. One in flight. Only a check made in a pause drafts a reply at the same time. When every word was already checked while it was spoken, the pause drafts on that judgement instead |
| Reply to a question | As soon as the judgement and the draft are both back, with no further wait |
| Reply to a finished point | After 2 s of silence in total |
| Unfinished thought | After 5 s of silence |
| "Give me a minute" | Quiet for 90 s or until the candidate speaks. If 90 s pass in silence, "Take your time." once |
| Detour | Ask at a pause (1 s of silence) after 3 flagged checks in a row, cut in after 6 |
| Misread | Ask after 2, cut in after 4 |
| End of an episode | 2 clean checks in a row. One ask and one cut-in per episode |
| Cut-in limit | 1 in 5 minutes, 3 in an interview. A cut-in that the limit blocks is not made |
| "Go on." | For a finished point with nothing to add, at most once a minute. Not written |
| Talked over | The browser stops playback after 300 ms of speech over it, except in a cut-in's first 3 s, and reports how much played. The line is written cut to that |
| Code being typed (a change in the last 10 s) | No "Go on." and no detour action. A misread still counts |
| Echo | While a line plays and 500 ms after, transcript that shares 60% of its words with that line is dropped |
| Candidate turn | Written when the interviewer takes the floor, after 3 s of silence, or at the first final past 80 words |
| Five minutes left | "We have about five minutes left." once, at the next pause |

A flagged passage (a detour or a misread) gets no ordinary reply. When the candidate starts speaking again while a reply is being drafted, the draft is dropped and nothing is written. When the session ends mid-sentence, the words heard so far, interim included, are written, and a line still playing is stopped.

The tests run one timeline for each rule, each with and without interim text, through a small simulator in `tests/voice/voice_sim.py` that answers the listener, drafts and playback by rule.
