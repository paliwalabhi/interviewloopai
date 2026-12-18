# Content format

Each problem is a folder with two TOML files, read by `interviewloop.content_format` with the standard library. A wrong or incomplete file fails to load, and the error names the file and the field.

The interviewer loads `problem.toml` only, so it never sees rubric levels.

## problem.toml

| Field | Rule |
|---|---|
| `id`, `title`, `version`, `statement` | Required, not empty. `id` is lower case letters, digits, `-` or `_` |
| `interview_type` | `coding` or `design` |
| `source`, `licence` | Required. Every problem records where it came from and under what licence |
| `[[stages]]` | At least one. Each has `id` (unique), `name`, `minutes` (above 0) and `goal` |
| `[[hints]]` | Optional. `level` 1 to 3, unique and rising, with `text` |
| `[[reference_ranges]]` | Optional, for design estimates. `label`, `low`, `high` (low not above high) and `unit` |

## rubric.toml

| Field | Rule |
|---|---|
| `id`, `version` | Required. Version every rubric |
| `problem_id`, `interview_type` | Must match the problem in the same folder |
| `[[dimensions]]` | At least one. `id` (unique) and `name`. Each needs at least one core signal |
| `[[signals]]` | `id` (unique), `dimension` (must exist), a yes/no `question`, and `weight` (`core` or `strong`) |
| `[[caps]]` | `id`, `dimension`, `max_level` (1 to 4) and exactly one condition: `hint_level_at_least` (1 to 3) or `hidden_pass_rate_below` (above 0, up to 1). Applied after the level rule |

## Views

`content_format/views.py` decides what a person or the interviewer model may see of a problem. The rule is code, so a new field stays hidden until it is added there.

| Function | Shows |
|---|---|
| `candidate_view(problem)` | Title, statement and stage names |
| `interviewer_view(problem)` | The above, plus each stage's minutes and goal, and the hint ladder |

Neither shows a signal, a cap or a reference range. `leaked_strings(text, problem, rubric)` lists any signal id, question, cap id, range label or range number found in a text. `python -m interviewloop.content_format.views <folder>` prints both views and exits 1 if either leaks.

## Design problems

A design problem can carry `[[reference_ranges]]`, which code compares with the numbers a candidate states. Each range comes from numbers in the statement, and the working is in a `notes.md` beside `problem.toml`. A test recomputes every range from the statement. The first design problem is `content/problems/shared-case/`.

## Check a folder

```text
python -m interviewloop.content_format content/problems/<id>
```

It prints the problem, the rubric version, and the core and strong signal count for each dimension. A sample pair for tests is in `tests/content_format/sample/`.
