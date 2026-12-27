# Voice: who has the floor

In a spoken interview the microphone stays open and there is no button to press. Code decides when the interviewer speaks. It lives in `src/interviewloop/voice/` and calls no provider and writes no event itself. The plan is [plans/phase-3.md](plans/phase-3.md), V4 and V5.

## The turn-taking core

`voice/floor.py` is pure: no I/O and no clock of its own. `step(state, input, now_ms)` takes one thing that happened and returns the new state and a list of actions. The same inputs at the same times always give the same actions. The conductor (V5) runs the actions and feeds their results back as inputs.

| Input | Meaning |
|---|---|
| `Heard(event)` | A speech event: `SpeechStarted`, `Interim`, `Final`, `SpeechStopped` or `Closing` (`docs/speech.md`) |
| `Tick()` | Time has passed. The conductor sends one every 250 ms |
| `Judged(check, judgement)` | The listener's answer to a `Check` (`docs/interviewer.md`) |
| `ReplyReady(draft, text)` | A drafted reply. Empty text means the interviewer has nothing to add |
| `PlaybackEnded(utterance, played_ms, done)`, `TalkedOver(utterance, played_ms)` | From the browser |
| `CodeChanged()` | The candidate changed the code |
| `MovingOn()` | The candidate leaves this question for the next one |
| `Ending()` | The session ends now, by the button or the clock |
| `Announce(text, kind)` | A checked line to say at the next pause, such as a hint offer |

| Action | Meaning |
|---|---|
| `RecordTurn(text)` | Write a candidate turn heard by speech |
| `Check(check, earlier, newest)` | Ask the listener about the newest words. One is in flight at a time |
| `Draft(draft, words)` / `DropDraft(draft)` | Draft a reply to words that may not be written yet, or throw it away |
| `Say(utterance, text, kind, log)` | Speak a line. `kind` is `reply`, `go_on`, `take_your_time`, `ask`, `cut_in`, `five_minutes` or `hint_offer`. `log` is false for "Go on", which is never written |
| `Stop(utterance)` | Stop the line playing now |
| `CommitSaid(utterance, text, kind, played_ms, done, log)` | Playback ended: write the line, cut to what the candidate heard. An `ask` or a `cut_in` is written as a probe with topic `redirect` |

The floor is `Nobody`, `CandidateSpeaking`, `Thinking(until_ms)` or `InterviewerSpeaking(utterance)`. A sound during `Thinking` is `CandidateSpeaking` until it stops, and keeps `until_ms` until words are heard. Interim text is optional: every rule but one works on finals alone, because a local engine sends none. The exception is a sound that never stops: with finals alone it cannot be told from a long answer, so the floor waits for the sound to stop or for words.

## The rules

`voice/policy.py` holds them as constants. They are starting values, and only the drift rows were tried, on made-up text.

| Rule | Value |
|---|---|
| Listener check | After 45 new words, counting interim words already sent once, and at each final followed by 1 s of silence. One in flight. Only a check made in a pause drafts a reply at the same time. When every word was already checked while it was spoken, the pause drafts on that judgement instead |
| Reply to a question | As soon as the judgement and the draft are both back, and at least 1 s after the last sound |
| A noise | A sound with no words keeps the reply being drafted and starts the silence again. Only words drop the reply |
| A sound that never stops | After 5 s with no new words it counts as a noise, and the floor is free again. This needs an engine that sends interim text |
| Reply to a finished point | After 2 s of silence in total |
| Unfinished thought | After 10 s of silence. A listener call that fails counts as unfinished |
| "Give me a minute" | Quiet for 90 s or until the candidate says something. A sound with no words, one that never stops included, leaves the 90 s running. If they pass with no words, "Take your time." once, at least 1 s after the last sound |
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
| Announcement | At a pause of 1 s, after any redirect question, and never over a line playing |

A flagged passage (a detour or a misread) gets no ordinary reply. When words are heard while a reply is being drafted, the draft is dropped, nothing is written yet, and the next pause is checked again, also when the words never get a final. When the session ends mid-sentence, the words heard so far, interim included, are written, and a line still playing is stopped.

The tests run one timeline for each rule, each with and without interim text, through a small simulator in `tests/voice/voice_sim.py` that answers the listener, drafts and playback by rule.

## The conductor

`voice/conductor.py` serves one spoken session over the voice socket (`docs/api.md`, "Voice"). It runs the actions above and is the only part that talks to the listener and the session service for a spoken session.

`voice/listening.py` is the only part that talks to speech to text. It owns the transcription, reconnects, the audio held meanwhile, the words half heard and mute. It reports to the conductor only by handing frames to playback and putting inputs on its queue. Its log lines carry the conductor's logger name.

`voice/playback.py` is the only part that talks to the voice and the only part that sends to the browser. It owns the outbox, the streaming of audio, the lock that asks the voice for one line at a time, the fixed lines kept in memory, and which lines are stopped or fully sent. It writes nothing, and reports a failed voice to the conductor. Its log lines carry the conductor's logger name too.

- **Spending**: before the socket opens, `api/voice.py` checks that the monthly cap covers listening and the voice together for the time left (`docs/speech.md`, "Spending"). If it does not, no speech connection is made, the log says `voice refused` with `reason=spend_cap`, and the page shows that the cap is reached and opens the message box. The interview goes on by typing.
- **Speech heard**: audio from the browser goes to speech to text, opened with the problem's `vocabulary`. Each interim and final is sent back as a caption and fed to the floor.
- **Checks**: the listener (`docs/interviewer.md`) is shown the passages with the newest code and drawing from the log.
- **Drafts**: the interviewer drafts its reply with the candidate's words added as a turn that is not written yet. The reply is asked for in checked mode, so it has passed the leak guard before anyone hears it, and in a spoken style: two sentences at most, with no lists or symbols. Nothing of the draft is written until it is spoken.
- **Speaking**: the `say` frame goes first, then the audio. The fixed lines ("Go on.", "Take your time.", the five-minute warning and the hint offer) are spoken once when the socket opens and then played from memory. Every other line is a reply that passed the leak guard, a hint from the problem file, or a redirect the listener's leak guard passed.
- **Writing**: a line is written when its playback ends, cut to the share of its audio that played. For a reply, a stage change is written first, then the reply as the interviewer's turn (the fixed line if it was withheld), then a hint if it gave one. An `ask` or a `cut_in` is written as a probe with topic `redirect`, a hint offer as the offer probe, and "Go on." not at all. A line stopped by the end is not written.
- **A lost report**: the browser reports when a line has played. If it says nothing, the conductor takes the line as played in full 5 s after its length, counted from when the last of its audio was sent. It logs the warning `voice playback not reported` with the utterance and the audio's length, writes the whole line, and turn-taking goes on. How much the candidate heard is then not known. A report that comes later changes nothing. While audio is still being sent, no such limit runs.
- **Hint offers**: every 30 s of quiet the conductor asks the interviewer's `nudge` whether to offer a hint, and says the offer at the next pause. The browser does not call `POST .../nudge` in a spoken session.
- **The next question**: before `POST .../next-question` starts it, the words heard are written with the question being left and a line playing is stopped. That line is not written. A reply being drafted, a redirect or a hint offer still waiting, and the count of flagged checks are dropped. The limits on cut-ins and "Go on." and the five-minute warning carry over, since they belong to the whole interview. The socket stays open and turn-taking goes on. If the candidate was mid-sentence, the final that follows repeats words already written, so those are left out and only the new ones go to the next question. A repeat of the request stops nothing. Speech to text keeps the vocabulary of the question that was open when the socket opened.
- **The end**: before `POST .../end` ends the session, the words heard are written and a line playing is stopped. If that write fails, `voice step failed` is logged with the session ID and error type, the words are not written, and the interview still ends. The clock's end is taken 1 s early for the same reason. When the browser leaves, what it reported is still carried out and the words heard are written.
- **A reconnect** starts a new conductor. It rebuilds from the log whether the five-minute warning was given and when cut-ins were made, and sends only events written from then on.
- **A lost speech connection**: the conductor opens a new one, after 0.5, 1 and 2 s. Audio that arrives meanwhile is kept, at most the last 10 s, and sent to the new connection. Words half heard when the connection was lost are written with `[inaudible]`, and the browser gets `ready` again once speech listens. Anything heard resets the count of tries.
- **Why a line ended** is logged (`docs/cli.md`, "Log"). `voice line ended` gives `reason=played`, `talked_over` or `audio_gap`, how long it played and how many of its words were kept. `audio_gap` is a warning: the browser ran out of audio before all of it was sent. `voice talked over` gives the loudest microphone level that stopped the line.
- **What speech to text returned** is logged, to trace words that never reach the transcript. `speech heard` gives `kind=started`, `stopped`, `interim` (the first of a passage) or `final`, and a word count. `speech ignored` with `reason=echo` means a final was taken for the interviewer's own voice and left out. Neither holds any words. A `final` with no `ignored` line, and no turn in the transcript, points past speech to text.
- **How the listener judged a passage** is logged. `listener verdict` gives the `assessment`, `finished`, and `redirect_kept`, which is true when a redirect question passed the leak guard. It holds neither the listener's reason, nor the redirect, nor any words. A failed call has no verdict line. It logs `listener call failed` or `listener failed` instead. To trace a silence, read the verdict first: `detour` and `misread` get no ordinary reply, and `wants_time` gets 90 s of quiet.
- **Failure**: if speech cannot start, or all three tries after a loss fail, the browser gets `fallback` and the candidate types through the HTTP routes. When the voice socket closes, whatever the close code, the page stops the microphone and its audio context, as it does when it closes voice itself. If the voice fails partway through a line, the line counts as said, since its text was shown.

Every service call runs in a worker thread, and events written by anyone (typed turns, code, the end) are sent to the browser at the next tick. A spoken session uses `INTERVIEWLOOP_VOICE_INTERVIEW_MODEL` for the interviewer and the listener, and the socket accepts pages from `INTERVIEWLOOP_VOICE_ORIGINS` besides the server's own, as long as the request names this machine in its `Host` header (`docs/api.md`, "Who may call"). `interviewloop serve` turns spoken interviews on only when speech can be built and that model has a key, and says so when it starts.

One voice connection is shared by every spoken session on a server, so only one session should speak at a time. That suits one person practising on their own machine.

The tests hold whole spoken sessions over the socket with `TextInSpeechToText`, which takes a frame of `SAY:` and the words as a spoken passage. `tools/e2e_server.py` uses it too.
