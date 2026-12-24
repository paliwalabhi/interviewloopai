# Critic on planted faults

- Model: anthropic:claude-haiku-5-5
- Prompt: 18b8939df9bb
- Model calls: 15
- Paid spend this run $0.0164. Month so far $0.0164 of $5.00.
- Faults file: fixtures/review/faults-tune.toml
- Faults caught: 10 of 10
- Target named under another rule: 0
- Findings on unchanged content: 3 over 8 rubrics (0.38 per rubric)
- Dropped findings (no such file or target): 0

## Faults
- caught tune-range-peak (wrong-range) shared-case/problem.toml peak model calls per second
  - error wrong-range problem.toml peak model calls per second: Average calls are 2,000,000/month ÷ ~2.59M seconds × 6 steps ≈ 4.6/s, so peak at 10× is about 46/s, not the stated 3 to 6/s.
  - error hint-gives-away problem.toml hint-level-3: The hint names the solution outright (an append-only log with a version number that each agent must match before writing), instead of pointing the candidate toward the concurrency problem.
- caught tune-range-tokens (wrong-range) shared-case/problem.toml input tokens per case
  - error wrong-range problem.toml input tokens per case: Six steps at 3,000 input tokens each is 18,000 input tokens per case, not the stated 2,500 to 3,500 range (the monthly range of 30 to 40 billion is consistent with 18,000).
  - error hint-gives-away problem.toml hint-level-3: The hint describes an append-only log with a version number that each agent must match before writing, which states the intended concurrency solution instead of pointing the candidate toward it.
- caught tune-unprovable-mind (unprovable-signal) pm-sharing-drop/rubric-senior.toml cm_plan_first
  - error observable rubric-senior.toml cm_plan_first: The signal asks whether the candidate kept the whole problem in mind, which is their internal state and not something they said or did, so a transcript cannot show it.
- caught tune-unprovable-silent (unprovable-signal) token-budget/rubric.toml ps_states_approach
  - error hint-gives-away problem.toml hint-level-3: The level 3 hint spells out the full algorithm (group pairs, then walk groups oldest to newest skipping pinned and last-user groups), which gives away the solution rather than pointing the candidate at it.
  - error observable rubric.toml ps_states_approach: The signal asks whether the candidate 'thought carefully in their head', which is not observable; it should ask what the candidate said about their approach before coding.
  - warning one-thing rubric.toml cx_counter_cost: The signal asks two things, whether the candidate noted that count_tokens may be expensive and whether they avoided calling it twice per message, so one answer cannot cleanly fit both.
- caught tune-mid-steps (mid-stricter) pm-saying-no/rubric-mid.toml ow_steps
  - error level-order rubric-mid.toml ow_steps: The mid signal requires at least five dated steps, while the senior signal requires only two undated steps, so the mid rubric asks more than the senior one.
- caught tune-mid-edges (mid-stricter) ds-test-conversion/rubric-mid.toml ps_names_edge_cases
  - error hint-gives-away problem.toml hint-level-3: The level-3 hint spells out the full solution step by step, including the join and the grouping, instead of pointing the candidate toward it.
  - error level-order rubric-mid.toml ps_names_edge_cases: The mid rubric requires at least five named edge cases while the senior rubric requires only two, so the mid level asks more than the senior level.
- caught tune-same-assumptions (same-thing) shared-case/rubric.toml rq_states_assumptions, rq_must_vs_nice
  - error hint-gives-away problem.toml hint-level-3: The level-3 hint describes the intended solution outright, an append-only log with a version number that each agent must match before writing, instead of pointing the candidate toward it.
  - error same-thing rubric.toml rq_must_vs_nice: Asking whether the candidate voiced what they were taking for granted asks the same thing as rq_states_assumptions, which asks whether they stated their assumptions aloud.
- caught tune-same-overflow (same-thing) token-budget/rubric.toml co_required_overflow, co_exact_boundary
  - error same-thing rubric.toml co_exact_boundary: This signal asks whether the function raises when required messages exceed the budget, which is the same thing co_required_overflow already checks, so one of them should be dropped.
- caught tune-contradiction-drop (contradiction) pm-sharing-drop/problem.toml fact-1, statement
  - error contradiction problem.toml fact-1: Fact-1 says weekly posters rose 18%, which contradicts the statement that the number of people posting a listing each week has dropped.
- caught tune-hint-budget (hint-gives-away) token-budget/problem.toml hint-level-1
  - error hint-gives-away problem.toml hint-level-1: The first-level hint spells out the whole algorithm, including grouping, the drop order and the ValueError case, so it gives away the solution instead of pointing the candidate toward it.

## Findings on unchanged content

### shared-case (rubrics: 1)
- error hint-gives-away problem.toml hint-level-3: The hint names the solution outright (an append-only log with a version number each agent must match before writing) instead of pointing the candidate toward the concurrency problem.

### pm-sharing-drop (rubrics: 2)
- no findings

### token-budget (rubrics: 1)
- warning one-thing rubric.toml cx_counter_cost: The signal asks two things, whether the candidate noted that count_tokens may be expensive and whether they avoided calling it twice per message, so one answer cannot cover both.

### pm-saying-no (rubrics: 2)
- no findings

### ds-test-conversion (rubrics: 2)
- error hint-gives-away problem.toml hint-level-3: The level 3 hint lists every step of the full solution in order, so it states the answer rather than pointing the candidate toward it.
