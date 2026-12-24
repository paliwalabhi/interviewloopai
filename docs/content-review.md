# Content review

`interviewloop review` checks a problem folder while content is written: against fixed rules, which call no model and need no key, and with `--critic`, by a model. The server never imports it.

Passing the rules or the critic does not mean the content is good. The rules catch plain mistakes, the critic's accuracy is not yet measured, and the owner still reviews each problem and rubric. The [plan](plans/content-review.md) adds the gates that replace that review.

Generating planted sessions and labelling them blind are also under `review` ([planted-sessions.md](planted-sessions.md#generated-sessions)).

```text
interviewloop review <problem-folder> [--critic <provider:model>] [--yes-spend]
interviewloop review --faults <file> --critic <provider:model> [--yes-spend]
```

The folder is loaded as the server loads it ([content-format.md](content-format.md)), and every rubric in it is checked, mid and senior. Each finding is one line:

```text
<severity> <rule> <file> <target>: <message>
```

`file` is the file at fault. `target` is a signal id, a hint such as `hint-level-2`, or `dimensions`.

It exits 0 when there is no error, with or without warnings. It exits 1 on any error, and on a folder that does not load, with the loader's message.

## Rules

| Rule | Severity | Fires when |
|---|---|---|
| `vague-word` | error | A signal question holds "well", "good", "clearly", "properly", "appropriate", "reasonable", "sensible" or "effective", or a form such as "effectively". "as well as" passes |
| `unobservable-verb` | error | A signal question holds "understand", "know", "aware" or "awareness", or a form such as "knows". "known", "unknown", "knowledge" and "context-aware" pass |
| `near-duplicate` | error | Two questions in one rubric are more than 75% alike by characters (`difflib`). Two questions that ask one thing in different words pass |
| `hint-leak` | error | A hint holds a signal id or question, a cap id, or a reference range's label or number |
| `two-asks` | warning | A question holds "and" followed by "say", "state", "name", "explain", "give", "describe", "show", "how", "what" or "why" |
| `dimension-count` | warning | A rubric has fewer than 5 or more than 8 dimensions ([rubric-guide.md](rubric-guide.md)) |

The rules match words, not meaning. A `two-asks` warning can be a deliberate two-part bar, or a list inside one question, such as "who asked and what they asked for".

## The critic

`--critic <provider:model>` also asks a model to read the folder, in one call with the problem and every rubric together, so that it can compare mid with senior. Only `problem.toml` and the rubric files are sent. Problem tests, solutions, starter files and `data.sql` are never read for it, so the critic cannot find a fault in them.

It uses the named model only, with no fallback, and checks `check_limits.toml` and the monthly spend cap as `check` does. A paid model is refused without `--yes-spend`, after printing the worst-case cost. Calls are spaced to the model's requests per minute, or 4 seconds apart on a free model with no listed limit. A reply that does not fit the schema gets one more try.

With a folder, it prints the rule findings and the critic's, and exits 1 on any error from either, or when the call fails. The report is saved to `check-runs/review/<time>/report.md`, which git ignores.

### Findings and targets

A critic finding has the same fields as a rule finding. `file` is `problem.toml` or a rubric file. `target` is one of these:

| File | Target | Names |
|---|---|---|
| `problem.toml` | `statement` | The statement |
| `problem.toml` | `fact-1`, `fact-2`, ... | A fact, counted from 1 in file order |
| `problem.toml` | `stage-<stage id>` | A stage, with its minutes and goal |
| `problem.toml` | `hint-level-1` to `hint-level-3` | A hint |
| `problem.toml` | a reference range's `label`, such as `input tokens per case` | A reference range |
| a rubric | a signal id | A signal, with its question, weight, stage and computed name |
| a rubric | a cap id | A cap |
| a rubric | `dimensions` | The list of dimensions |

A rubric file is named as it is on disk: `rubric.toml`, `rubric-mid.toml` or `rubric-senior.toml`. Code drops a finding whose file and target are not in the folder, and the report counts and lists the dropped ones.

Each finding names one rule. The model picks the rule, and code sets the severity.

| Rule | Severity | About |
|---|---|---|
| `one-thing` | warning | A signal asks two things |
| `observable` | error | A signal asks what cannot be seen |
| `clear-bar` | error | A signal does not say how much counts |
| `quote-provable` | error | No quote could show the signal |
| `one-place` | error | A signal cannot be judged from one place |
| `same-thing` | error | Two signals ask one thing |
| `stage-misuse` | error | A signal could be shown before its `stage` |
| `level-order` | error | The mid rubric asks more than the senior one |
| `wrong-range` | error | A reference range does not follow from the facts |
| `contradiction` | error | Two parts of the content disagree |
| `hint-gives-away` | error | A hint states the answer |

The first seven come from [rubric-guide.md](rubric-guide.md).

## Planted faults

`--faults <file>` measures the critic. It applies each fault to a temporary copy of a real problem folder, asks the critic about that copy, and also about each folder the file names, unchanged. `--problems-dir` says where those folders are, `content/problems` by default.

A fault is **caught** when a finding names the fault's `file` and one of its `targets`, under a rule that fits its `kind`. The message is not compared.

| Fault kind | Rules that catch it |
|---|---|
| `wrong-range` | `wrong-range` |
| `unprovable-signal` | `quote-provable`, `observable`, `one-place` |
| `mid-stricter` | `level-order` |
| `same-thing` | `same-thing` |
| `contradiction` | `contradiction` |
| `hint-gives-away` | `hint-gives-away` |

The report gives:

- faults caught out of all faults. A catch that the unchanged folder also gets is marked, because it may not come from the fault
- faults missed where a finding still named the target, under another rule
- every finding on the unchanged folders, and their number per rubric. The content is assumed to be sound, so read them: one may be a real fault
- dropped findings, the model, a hash of the critic's system prompt and reply schema, the model calls and the paid spend

If any call fails, no score is reported. It exits 0 when every call succeeded, whatever the score, and 1 otherwise.

There are two files, so that the prompt is not fitted to the faults that measure it:

| File | Use | Written by |
|---|---|---|
| `fixtures/review/faults-tune.toml` | Change the prompt until it catches these | Whoever writes the prompt |
| `fixtures/review/faults-held.toml` | Measure, once the prompt is fixed | Someone who has not read `src/interviewloop/review/critic.py` |

The prompt's author does not read the held-out file or its report. If the prompt or the model changes after a held-out run, that file is spent: write new faults.

### Fault file format

A TOML file with one `[[faults]]` table per fault. The plan asks for 10 in each file, and a test checks every committed `faults-*.toml`.

```toml
[[faults]]
id = "tune-mid-edges"            # unique in the file: lower case, digits, - and _
kind = "mid-stricter"
problem = "ds-test-conversion"   # folder name under content/problems
file = "rubric-mid.toml"         # the file that changes, and the one a finding must name
targets = ["ps_names_edge_cases"]  # a finding on any of these catches it
old = '''name at least two edge cases'''
new = '''name at least five edge cases'''
```

| `kind` | The change |
|---|---|
| `wrong-range` | A reference range that the facts do not give |
| `unprovable-signal` | A signal that no quote could prove |
| `mid-stricter` | A mid signal that asks more than the senior one |
| `same-thing` | Two signals that ask one thing in different words. Name both in `targets` |
| `contradiction` | A fact that contradicts the statement |
| `hint-gives-away` | A hint that states the answer |

`old` is replaced by `new` in `file`. It is matched exactly, line breaks included. `'''...'''` keeps quotes and backslashes as written.

The command stops before any model call when:

- `old` does not occur exactly once, or `new` equals it
- the changed folder does not load
- a target is not in `file` of the changed folder (see the table of targets above)

A test also requires that the fixed rules report the same findings on the changed folder as on the unchanged one, so that no fault is one the rules already catch.

## Measured results

| Faults | Model | Prompt | Caught | Findings per unchanged rubric | Report |
|---|---|---|---|---|---|
| tune | `anthropic:claude-haiku-5-5` | 18b8939df9bb | 10 of 10 | 0.38 | [report](reports/2026-12-24-critic-haiku-tune.md) |
| held-out | `anthropic:claude-haiku-5-5` | 18b8939df9bb | 7 of 10 | 0.43 | [report](reports/2026-12-24-critic-haiku-held.md) |

One run each, on 10 faults, so the counts are point estimates with no interval. The held-out file has now been used: a changed prompt or model needs new held-out faults.
