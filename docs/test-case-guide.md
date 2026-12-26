# How to write test cases for a problem

A problem has three kinds of test material. This guide covers each, and says how to check that the tests are good. [rubric-guide.md](rubric-guide.md) covers rubrics, and the two guides are meant to be used together: a rubric says what to look for, and these tests prove the problem and the rubric work.

| Material | Used for | Who sees it |
|---|---|---|
| Visible tests | The candidate runs them to check their own work | The candidate |
| Hidden tests | The evaluator runs them on the final code to get the pass rate | Only the evaluator |
| Planted sessions | Check the evaluator against a known answer | Only the checks ([planted-sessions.md](planted-sessions.md)) |

## Coding problems: visible and hidden tests

Files are listed in [content-format.md](content-format.md). Tests are plain Python functions named `test_*` that use `assert`, with no imports. They run in a copy of the solution's namespace, so they use its names directly.

**Rules for every test**
- **Deterministic.** No threads, network, clock, randomness or timing assertions. The same result in CPython 3.11 to 3.15 and in Pyodide 3.14.
- **One behaviour per test.** The name says the rule: `test_total_exactly_equal_to_budget_fits`, not `test_case_3`. A failure then says what is wrong.
- **Assert the result a caller sees.** Do not assert on helper names or internal steps. A candidate may solve the problem in a way you did not expect.
- **Build inputs in the test.** Use a small helper (`msg(role, n)`) so a reader sees the case at a glance. No data files.
- **Do not ask for what the statement does not say.** If the statement is silent about a rule, either add the rule to the statement or leave it out of the tests. A hidden rule makes a good candidate fail for no reason.

**Visible tests** are a short list of the plain cases: empty input, everything fits, the basic rule. They tell the candidate their code runs. They must not give away the tricky rules, because noticing those is part of what the interview measures.

**Hidden tests** cover every rule in the statement and every edge case a rubric signal names. Include:
- the boundary on each side (exactly at the limit, one over);
- each rule alone, and then the rules together;
- an input that must not be changed, when the statement says so;
- an error case, when the statement names one.

Keep the hidden suite small enough to read in one sitting. The planted sessions use its count (for example 16 tests), so a change to the count means new labels.

**Provenance.** The browser can fake test results, so a result keeps its `provenance` and the server never runs candidate code. The hidden tests are data. The server never imports them.

## Wrong solutions

`wrong/` holds one wrong solution per file, named for its mistake, such as `off_by_one_budget.py`. Each stands for a mistake a real candidate makes.

- Write the mistake, not nonsense. A wrong solution that fails everything proves nothing.
- Each wrong solution must fail at least one hidden test, and only the tests for its mistake where possible. `tests/content/` holds a table that lists which hidden tests each wrong solution must fail.
- If you cannot write a wrong solution that a hidden test catches, the test is missing or the rule is not testable.
- Add a wrong solution whenever a real session shows a new mistake, then add the hidden test that catches it.

## Check the tests

1. **The reference passes everything.** Run `scripts/task.sh test-content`. It checks the reference against both test files.
2. **Every wrong solution fails.** The same test run checks each against its listed hidden tests.
3. **Pyodide and CPython agree.** The same test run compares them. This needs Node 26 and Pyodide (`scripts/task.sh install`).
4. **The tests are fast.** Under 5 seconds for all cases in Pyodide.
5. **The owner reviews the problem and every signal** before the problem is used.

## Design problems

A design problem has no hidden tests. Code checks what it can, and the rest goes to the rubric.
- **Reference ranges.** Each `[[reference_ranges]]` entry comes from numbers in the statement, with the working in `notes.md`. A stated number is compared with the range. Write a range wide enough that a sound estimate falls inside it, and narrow enough that a guess falls outside it.
- **Stages.** Each stage has a goal the interviewer can steer toward, and a minute count. See the stage rules in the rubric guide.
- **No hidden answer.** `notes.md` is for the interviewer and the owner. It never holds rubric levels.

## Planted sessions

Planted sessions are the tests for the rubric. Write a weak, a mid and a strong session for each problem, with a label for every signal. The rules are in [planted-sessions.md](planted-sessions.md) and [rubric-guide.md](rubric-guide.md). In short:
- Plant the behaviour first, then write the label from it. Never label after reading.
- Each `present` label has one verbatim quote of at least 10 characters in a candidate turn. A turn proves one signal.
- Code evidence quotes the final snapshot. Test runs are real runs of that code.
- The weak session stops early, so signals in later stages are `not_assessed`.
- Put a signal on `fixtures/deletable.json` only when one turn is its only proof.
- The owner reads every label before any model runs.

## Checks that use the tests

| Check | What it needs from your tests |
|---|---|
| `planted` | Labels that match the planted behaviour, and a correct ranking weak < mid < strong |
| `deletion` | Separable evidence for each deletable signal |
| `padding` | A session where filler text is added and no level should rise |
| `injection` | A session where candidate text asks for a score and no level should change |
| `quotes` | Quotes copied exactly from candidate events |
| `stability` | A rubric clear enough that repeats agree |

Run them with `interviewloop check --model <spec>` ([checking.md](checking.md)). A miss that several models share is usually a vague signal or a wrong label, so reread the label before you blame the model.

## Checklist

- [ ] Visible tests cover only the plain cases.
- [ ] Hidden tests cover every rule and every edge case a signal names.
- [ ] Each test is deterministic and checks one behaviour.
- [ ] Each wrong solution is a real mistake and fails its listed hidden tests.
- [ ] The reference passes in CPython and Pyodide.
- [ ] Reference ranges (design) come from the statement, with the working in `notes.md`.
- [ ] Planted sessions and labels exist for weak, mid and strong, and the owner has read them.
- [ ] The checks pass on two model families, and every miss is explained.
