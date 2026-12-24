# Content review

`interviewloop review` checks a problem folder against fixed rules, while content is written. It calls no model and needs no key. The server never imports it.

Passing the rules does not mean the content is good. They catch plain mistakes, and the owner still reviews each problem and rubric. The [plan](plans/content-review.md) adds the gates that replace that review.

```text
interviewloop review <problem-folder>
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
