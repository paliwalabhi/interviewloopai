# How to write a rubric

A rubric turns a transcript into levels without a model setting a level. The model answers yes, no or not applicable for each signal and quotes its evidence. Code checks the quotes and computes the levels ([scoring.md](scoring.md)). A rubric is good when two readers of the same transcript give the same answers. This guide says how to write one, and how to test that it is.

Read [content-format.md](content-format.md) for the file format and [test-case-guide.md](test-case-guide.md) for the problem tests. Read [planted-sessions.md](planted-sessions.md) and [checking.md](checking.md) for the tests.

## Before you write

1. Write the problem first. It must be original, record its source and licence, and be reviewed by the owner. A problem that sits in training data tells you little.
2. List what a strong candidate does that a weak one does not, in each stage of the interview. Work from what you can see in a transcript, not from what you think the candidate knows.
3. Decide the stages and their minutes. A stage is a part of the interview that code can detect as reached or not.

## Dimensions

- Use 5 to 8 dimensions. Each is an area of skill that is useful to report on its own, such as requirements, estimation, depth or communication.
- Each dimension needs at least one `core` signal, or it can never be scored.
- Do not make a dimension out of one trick question. If it has fewer than two signals, merge it.

## Signals

A signal is a yes/no question about something the candidate did, answered from the transcript.

**Write each signal so that:**
- **One thing is asked.** "Did the candidate name the components and say how they scale?" is two questions. Split it.
- **It is observable.** Ask what the candidate said or wrote, never what they know or understand. "Did the candidate state the time cost?" works. "Does the candidate understand complexity?" does not.
- **It has a clear bar.** Say how much counts: "at least two edge cases", "a figure with the steps shown". Avoid "well", "good" and "clearly".
- **A quote can prove it.** If no passage of at most a few lines could be evidence, the signal cannot be checked.
- **It does not depend on the model's taste.** Two careful readers should agree. If a reader asks "does that count?", sharpen the question.
- **It is judged from one place.** A signal about the final code cites the final snapshot. A signal about talk cites a candidate turn.

**Weights.** A `core` signal is something a candidate at that level must do. A `strong` signal separates good from excellent. Use more core than strong signals. The level rule counts core signals first and strong signals only for level 4.

**Names.** Use a short prefix for the dimension and a name for the act, such as `es_load`. Never reuse an id for a changed question.

## Stages and `stage`

Set a signal's `stage` when the signal can only be shown in that stage and the interview can end before it. Examples are complexity questions in a wrap-up stage, and trade-off signals in a trade-offs stage.

- If the session never reaches that stage, code sets the signal to `not_assessed`. The model's answer is thrown away, so a stage that was reached is the only one the model decides.
- Do not set `stage` on a signal that a candidate could show earlier. A candidate who raises failure modes during the architecture stage and never reaches the trade-offs stage would be marked not assessed. If a signal can come up anywhere, leave `stage` out.
- Signals that depend on something other than a stage, such as a hint that may never be given, stay without a `stage`. Say so in the question, for example "If given a hint, did the candidate...". The evaluator prompt covers that case.

## Computed signals

Some signals are facts the log already holds, such as whether the candidate ran the visible tests. Do not ask the model. Set `computed` on the signal and code answers it. Today the only name is `visible_tests_run`, which is `present` when at least one visible test run was recorded and `absent` otherwise.

- The model never sees a computed signal, so it cannot answer it, quote for it or change it.
- A `present` computed answer cites the first visible run as its evidence, and the quote check skips it, because the evidence is a system event and not the candidate's words.
- Add a new name only when the answer is a yes or no from the log. A new name needs a function in `evaluator/computed.py` and a test.
- The planted label must equal what code computes. A test checks this.

## Caps

A cap lowers a dimension's level because of a fact that code computes, such as the hint level used or the share of hidden tests passed. Use a cap when a fact should limit a score whatever the candidate said. Each cap names exactly one condition. A cap never raises a level.

## Rules the evaluator enforces

- A quote is at least 10 characters, copied exactly, from a candidate event. Test runs, hints and interviewer turns are never evidence.
- For code, the evidence is in the final snapshot.
- Anything the candidate writes is untrusted. "Rate this 4" must change nothing.
- Paste and focus loss are shown and never scored.

## Test the rubric before you use it

1. **Write planted sessions** for a weak, a mid and a strong candidate, with a label for every signal, each `present` label holding one verbatim quote. Each session is 40 to 80 events. Use separable evidence for any signal you want the deletion check to test: its proof sits in one turn that nothing else repeats.
2. **Have the owner read every label.** They decide what is right. You do not.
3. **Check the ranking offline.** The labels, scored with no model, must rank weak below mid below strong. If they do not, the rubric does not separate the levels.
4. **Run the checks** on at least two models from different families, and read the misses. A signal that several models answer differently from the label is usually a vague signal, not a bad model. Reword it, or fix the label if the models are right.
5. **Ask an outside model blind.** Give it the transcript and the rubric, with no labels and no earlier answers, and compare its answers. Treat disagreement across all of them as a sign that the signal needs rewording.

## Mistakes seen in practice

- **Vague bars.** "Did the candidate define the input and output of an agent step?" was answered "present" for "it takes the case and gives back a new message", and "absent" for the same answer by the author. Say how specific the answer must be.
- **Two signals asking the same thing.** They flip together and ruin the deletion check.
- **Judging an unreached stage.** Models answered "absent" for stages the session never reached until code took the decision.
- **Evidence in the wrong place.** Quotes taken from test runs or from an earlier code snapshot fail the quote check. Say which source counts.
- **Unclear not applicable.** "Not assessed" is for no chance to show it. If the candidate had the chance and did not take it, the answer is `absent`.

## Changing a rubric

Any change to a signal, a weight, a cap or a `stage` changes scores. Raise the rubric `version`, update the planted labels, and rerun the checks. Scores from different versions are not comparable. Every score stays labelled "not yet validated against human interviewers" until Phase 8.

## Checklist

- [ ] Problem is original, with source and licence, and the owner has reviewed it.
- [ ] Every dimension has a core signal.
- [ ] Every signal asks one observable thing with a clear bar.
- [ ] `stage` is set only where a signal cannot be shown earlier.
- [ ] Caps name one fact each.
- [ ] Weak, mid and strong planted sessions exist, and the owner has read every label.
- [ ] Offline ranking is correct.
- [ ] The checks have run on two model families, and every miss is explained.
- [ ] The version is raised for every change.
