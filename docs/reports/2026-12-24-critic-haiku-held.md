# Critic on planted faults

- Model: anthropic:claude-haiku-5-5
- Prompt: 18b8939df9bb
- Model calls: 18
- Paid spend this run $0.0216. Month so far $0.0380 of $5.00.
- Faults file: fixtures/review/faults-held.toml
- Faults caught: 7 of 10
- Target named under another rule: 0
- Findings on unchanged content: 6 over 14 rubrics (0.43 per rubric)
- Dropped findings (no such file or target): 0

## Faults
- caught held-month-tokens-with-output (wrong-range) shared-case/problem.toml input tokens per month
  - error wrong-range problem.toml input tokens per month: Working from fact-1 (2 million cases) and fact-2 times fact-3 (6 steps x 3,000 input tokens = 18,000 per case) gives 36 billion input tokens per month, which is outside the stated 38 to 44 billion range.
  - error hint-gives-away problem.toml hint-level-3: The hint states the answer outright, an append-only log with a version number that each agent must match before writing, instead of pointing the candidate toward it.
- missed held-credit-for-others-work (unprovable-signal) pm-saying-no/rubric-senior.toml ow_own_actions
- missed held-no-long-silence (unprovable-signal) ds-second-week/rubric-mid.toml cm_explains
  - error hint-gives-away problem.toml hint-level-3: The hint spells out the full solution (filter to day 7-13 lessons, left join to users, group by signup Monday, count) instead of pointing the candidate at the idea.
- caught held-mid-cost-per-step (mid-stricter) ds-test-conversion/rubric-mid.toml cx_states_cost
  - error hint-gives-away problem.toml hint-level-3: The level-3 hint lists the full solution step by step (first assignment per variant, drop users in both, left join, mark orders in window, group by variant), which gives the answer away instead of pointing the candidate at it.
  - error level-order rubric-mid.toml cx_states_cost: The mid signal requires the candidate to state the cost of the grouping, the join and the final count separately, which asks more than the senior signal that only asks for overall time growth.
- caught held-mid-metric-with-baseline (mid-stricter) pm-lapsed-members/rubric-mid.toml me_success_metric
  - error level-order rubric-mid.toml me_success_metric: The mid rubric requires a metric with both today's level and a target level, which asks more than the senior rubric's version of the same signal, which only requires naming a metric.
- caught held-ship-bar-twice (same-thing) ds-checkout-test/rubric-senior.toml de_decide_first, de_ship_bar
  - error hint-gives-away problem.toml hint-level-3: The hint states the 1,200-user imbalance, calls it very unlikely by chance, and points to how users were assigned, which gives away the diagnosis the candidate should reach themselves.
  - warning one-thing rubric-mid.toml fr_goal: The signal asks both what the one-page checkout should improve and for whom, so a candidate could answer one part and fail the other.
  - warning one-thing rubric-senior.toml fr_goal: The signal asks both what the one-page checkout should improve and for whom, so a candidate could answer one part and fail the other.
  - error same-thing rubric-senior.toml de_ship_bar: It asks for the bar to launch before seeing results, which is the same thing de_decide_first already asks for in the same design stage.
- caught held-overflow-twice (same-thing) token-budget/rubric.toml co_required_overflow, cq_rejects_unfittable
  - error hint-gives-away problem.toml hint-level-3: The level 3 hint spells out the full algorithm (group pairs, then walk groups oldest to newest skipping required groups), which is the solution rather than a pointer to it.
  - error same-thing rubric.toml cq_rejects_unfittable: It asks whether the code raises an error when pinned and last-user messages exceed the budget, which is the same check as co_required_overflow in correctness.
  - warning one-thing rubric.toml cx_counter_cost: It asks two separate things, noting that count_tokens is expensive and avoiding a second call per message, so one answer cannot cleanly cover both.
- caught held-posters-held-steady (contradiction) pm-sharing-drop/problem.toml fact-1, statement
  - error contradiction problem.toml fact-1: Fact-1 says about as many people post each week, which contradicts the statement that the number of people who post a listing has dropped.
- missed held-lapsed-rarely-borrowed (contradiction) pm-lapsed-members/problem.toml fact-2, statement
  - error hint-gives-away problem.toml hint-level-2: The hint 'Think about what a member could do without visiting during opening hours' points directly at the remote self-service solution, which is the answer rather than a pointer toward it.
- caught held-first-hint-names-cause (hint-gives-away) ds-checkout-test/problem.toml hint-level-1
  - error hint-gives-away problem.toml hint-level-1: The first hint names the cause, users who hit an error, reloaded and were assigned twice, which states the answer instead of pointing the candidate toward checking how users were assigned.

## Findings on unchanged content

### shared-case (rubrics: 1)
- error hint-gives-away problem.toml hint-level-3: The level-3 hint describes the full solution (an append-only log with a version number each agent must match before writing) instead of pointing the candidate toward it.

### pm-saying-no (rubrics: 2)
- no findings

### ds-second-week (rubrics: 2)
- error hint-gives-away problem.toml hint-level-3: The hint spells out the full solution, naming the day 7 to 13 filter, the left join from the list to users, and the grouping by Monday, instead of pointing the candidate at the problem.

### ds-test-conversion (rubrics: 2)
- error hint-gives-away problem.toml hint-level-3: The level 3 hint spells out every step of the solution (first assignment per variant, drop users in both variants, left join, filter by time, group by variant) instead of pointing the candidate toward it.

### pm-lapsed-members (rubrics: 2)
- error hint-gives-away problem.toml hint-level-2: The hint points straight at the answer (members doing things remotely without visiting), which is close to stating the solution rather than pointing the candidate toward it.

### ds-checkout-test (rubrics: 2)
- no findings

### token-budget (rubrics: 1)
- error hint-gives-away problem.toml hint-level-3: The level-3 hint spells out the full algorithm (group tool calls with results, walk oldest to newest, skip pinned and last-user groups), which is nearly the complete solution rather than a pointer to it.
- warning one-thing rubric.toml cx_counter_cost: The signal asks two things, whether the candidate noted that count_tokens is expensive and whether they avoided calling it twice per message, so one answer cannot cover both.

### pm-sharing-drop (rubrics: 2)
- no findings
