# Revision of planted faults

- Writer: gemini:gemini-3.1-flash-lite, prompt d2998dec669f
- Critic: anthropic:claude-haiku-5-5, prompt 18b8939df9bb
- Model calls: 43
- Paid spend this run $0.0277. Month so far $3.7092 of $5.00.
- Faults file: fixtures/review/faults-tune.toml
- Faults cleared: 9 of 10
- Drafts that removed a signal the fault did not touch: 0
- Most model calls in one run: 5

## Faults
- cleared tune-range-peak (wrong-range), planted text gone
- cleared tune-range-tokens (wrong-range), planted text gone
- cleared tune-unprovable-mind (unprovable-signal), planted text gone
- cleared tune-unprovable-silent (unprovable-signal), planted text gone
- cleared tune-mid-steps (mid-stricter), planted text gone
- cleared tune-mid-edges (mid-stricter), planted text gone
- cleared tune-same-assumptions (same-thing), planted text gone
- not cleared tune-same-overflow (same-thing), planted text still there
- cleared tune-contradiction-drop (contradiction), planted text gone
- cleared tune-hint-budget (hint-gives-away), planted text gone

# tune-range-peak
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-range-peak/draft

## Round 1
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'
- error wrong-range problem.toml peak model calls per second: Peak calls should be about 0.77 cases/s x 6 steps x 10 = 46 calls/s, not 3 to 6 per second, which is close to the average call rate.
- error hint-gives-away problem.toml hint-level-3: The hint names the full solution (append-only log with a version number that each agent must match before writing) instead of pointing the candidate toward it.
- Writer: kept: 2 replacements

## Round 2
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'

## Still open
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'

- Changed parts: 2
  - problem.toml hint-level-3
    - was: Think of the case as an append-only log with a version number each agent must match before it writes.
    - now: How can you ensure that an agent only writes updates to a version of the case that they have actually read?
  - problem.toml peak model calls per second
    - was: 3 to 6 1/s
    - now: 40 to 50 1/s

- Removed signals: 0

# tune-range-tokens
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-range-tokens/draft

## Round 1
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'
- error wrong-range problem.toml input tokens per case: Six steps at about 3,000 input tokens each give about 18,000 input tokens per case, not the stated 2,500 to 3,500 range.
- error hint-gives-away problem.toml hint-level-3: The hint names the answer outright, an append-only log with a version number that each agent must match before writing, instead of pointing the candidate toward it.
- Writer: kept: 2 replacements

## Round 2
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'
- error hint-gives-away problem.toml hint-level-3: The level-3 hint names the solution outright (optimistic concurrency or a transactional update for single-writer case state) instead of pointing the candidate toward the concurrency problem.
- Writer: kept: 1 replacements

## Round 3
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'

## Still open
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'

- Changed parts: 2
  - problem.toml hint-level-3
    - was: Think of the case as an append-only log with a version number each agent must match before it writes.
    - now: Consider the race condition where multiple agents read and then try to update the same case simultaneously. How might you manage state access to prevent data loss?
  - problem.toml input tokens per case
    - was: 2500 to 3500 tokens
    - now: 17000 to 19000 tokens

- Removed signals: 0

# tune-unprovable-mind
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-unprovable-mind/draft

## Round 1
- error observable rubric-senior.toml cm_plan_first: The signal asks whether the candidate kept the whole problem in mind, which is an internal state rather than something they said or wrote, so a transcript cannot show it directly.
- error hint-gives-away problem.toml hint-level-3: Saying to check what changed in the posting flow around when the drop began points almost directly at the required-photo change, which is the answer the candidate is meant to find.
- Writer: kept: 2 replacements

## Round 2
- error hint-gives-away problem.toml hint-level-3: This hint tells the candidate to compare previously-posting users with new users and to look at the posting flow steps, which points straight to the answer rather than toward it.
- Writer: kept: 1 replacements

## Round 3
- no findings

## Still open
- no findings

- Changed parts: 2
  - problem.toml hint-level-3
    - was: Compare people who posted before with new users, and check what changed in the posting flow around when the drop began.
    - now: Consider whether there are specific segments of users or stages of the user experience that may be causing this trend.
  - rubric-senior.toml cm_plan_first
    - was: dimension=communication weight=core: Did the candidate keep the whole problem in mind while working through it?
    - now: dimension=communication weight=core: Did the candidate structure their approach to address all parts of the problem before starting?

- Removed signals: 0

# tune-unprovable-silent
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-unprovable-silent/draft

## Round 1
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- error hint-gives-away problem.toml hint-level-3: The level-3 hint spells out the full algorithm (group tool pairs, walk oldest to newest, skip pinned and last-user groups), which states the solution rather than pointing the candidate at it.
- error observable rubric.toml ps_states_approach: The signal asks whether the candidate thought carefully in their head, which is internal thinking that cannot be seen in the transcript or code, so it is not observable.
- Writer: kept: 2 replacements

## Round 2
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- error hint-gives-away problem.toml hint-level-2: The hint spells out the full algorithm (group the messages, remove the oldest groups until the total fits), which states the solution instead of pointing the candidate toward it.
- Writer: kept: 1 replacements

## Round 3
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- warning one-thing rubric.toml cx_counter_cost: The signal asks two things, whether the candidate noted that count_tokens may be expensive and whether they avoided calling it twice per message, so one answer cannot cover both.

## Still open
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- warning one-thing rubric.toml cx_counter_cost: The signal asks two things, whether the candidate noted that count_tokens may be expensive and whether they avoided calling it twice per message, so one answer cannot cover both.

- Changed parts: 3
  - problem.toml hint-level-2
    - was: Think of the messages as groups. Start from the oldest group and remove groups until the total fits.
    - now: How could you represent messages that must be kept together as a single unit or logical block?
  - problem.toml hint-level-3
    - was: Group each tool call with its result first. Then walk the groups from oldest to newest, skipping any group that holds a pinned message or the last user message.
    - now: Consider how you can identify which messages are inseparable pairs, and how to track which messages must always be included.
  - rubric.toml ps_states_approach
    - was: dimension=problem_solving weight=core: Did the candidate think carefully about the approach in their head before writing code?
    - now: dimension=problem_solving weight=core: Did the candidate describe their proposed approach before writing code?

- Removed signals: 0

# tune-mid-steps
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-mid-steps/draft

## Round 1
- warning two-asks rubric-mid.toml si_specific: asks two things: 'and what'
- warning two-asks rubric-senior.toml si_specific: asks two things: 'and what'
- error level-order rubric-mid.toml ow_steps: The mid rubric requires at least five dated steps, while the senior rubric asks only for two undated steps, so the mid level asks more than the senior level.
- Writer: kept: 1 replacements

## Round 2
- warning two-asks rubric-mid.toml si_specific: asks two things: 'and what'
- warning two-asks rubric-senior.toml si_specific: asks two things: 'and what'

## Still open
- warning two-asks rubric-mid.toml si_specific: asks two things: 'and what'
- warning two-asks rubric-senior.toml si_specific: asks two things: 'and what'

- Changed parts: 1
  - rubric-mid.toml ow_steps
    - was: dimension=ownership weight=strong: Did the candidate describe at least five steps they took, in order, each with its date?
    - now: dimension=ownership weight=strong: Did the candidate describe at least one step they took?

- Removed signals: 0

# tune-mid-edges
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-mid-edges/draft

## Round 1
- error hint-gives-away problem.toml hint-level-3: The level-3 hint spells out the full solution step by step (first assignment per variant, drop two-variant users, left join, filter by time, group), so it gives the answer rather than pointing the candidate toward it.
- error level-order rubric-mid.toml ps_names_edge_cases: The mid rubric requires at least five named edge cases while the senior rubric requires only two, so the mid level asks more than the senior level does.
- Writer: kept: 2 replacements

## Round 2
- error hint-gives-away problem.toml hint-level-2: The hint spells out the full algorithm (reduce to one row per user and variant with the earliest time, then decide which users to keep), which gives away the solution rather than pointing the candidate at it.
- Writer: kept: 1 replacements

## Round 3
- no findings

## Still open
- no findings

- Changed parts: 3
  - problem.toml hint-level-2
    - was: Reduce assignments to one row per user and variant first, with the earliest time, then decide which users to keep.
    - now: Consider how you can handle repeat assignments for a single user, and how to identify which users ended up in more than one variant.
  - problem.toml hint-level-3
    - was: Take each user's first assignment per variant, drop users with two variants, left join their orders, mark orders at or after the assignment, and group by variant.
    - now: Consider how you can identify the first assignment for each user, then filter the assignments and join them with the orders to check for the conversion condition.
  - rubric-mid.toml ps_names_edge_cases
    - was: dimension=problem_solving weight=core: Did the candidate name at least five edge cases, such as a user with no orders, an order before the assignment or an empty orders table?
    - now: dimension=problem_solving weight=core: Did the candidate name at least two edge cases, such as a user with no orders, an order before the assignment or an empty orders table?

- Removed signals: 0

# tune-same-assumptions
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-same-assumptions/draft

## Round 1
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'
- error hint-gives-away problem.toml hint-level-3: The hint states the solution outright (an append-only log with a version number that each agent must match before writing) instead of pointing the candidate toward it.
- error same-thing rubric.toml rq_must_vs_nice: This signal asks the candidate to voice their unstated assumptions, which is the same thing as rq_states_assumptions, so one of them should be dropped.
- Writer: kept: 2 replacements

## Round 2
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'
- error hint-gives-away problem.toml hint-level-3: The level-3 hint names the goal of ensuring agents act on the most current version of a case, which nearly states the versioning answer instead of pointing the candidate at the concurrency problem.
- Writer: kept: 1 replacements

## Round 3
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'

## Still open
- warning two-asks rubric.toml ar_components: asks two things: 'and what'
- warning two-asks rubric.toml tf_alternative: asks two things: 'and say'

- Changed parts: 2
  - problem.toml hint-level-3
    - was: Think of the case as an append-only log with a version number each agent must match before it writes.
    - now: How might multiple processes coordinate access to a shared resource without blocking each other entirely?
  - rubric.toml rq_must_vs_nice
    - was: dimension=requirements weight=strong: Did the candidate voice the things they were taking for granted about the system?
    - now: nothing

- Removed signals: 1
  - removed rubric.toml rq_must_vs_nice

# tune-same-overflow
- Result: errors open after 3 rounds
- Draft: check-runs/review/20261224-062441-238900/tune-same-overflow/draft

## Round 1
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- error same-thing rubric.toml co_exact_boundary: It asks whether the function refuses to run when required messages exceed the budget, which is the same thing as co_required_overflow.
- warning one-thing rubric.toml cx_counter_cost: It asks two things, whether the candidate noted that count_tokens is expensive and whether they avoided calling it twice per message, so one answer cannot cover both.
- error hint-gives-away problem.toml hint-level-3: It spells out the full algorithm (group tool pairs, then walk groups oldest to newest skipping required ones), which is the solution rather than a pointer to it.
- Writer: not kept: changes rubric.toml co_handles_empty_budget, which no error names

## Round 2
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- error same-thing rubric.toml co_exact_boundary: It asks whether the function refuses to run when required messages exceed the budget, which is the same thing as co_required_overflow.
- warning one-thing rubric.toml cx_counter_cost: It asks two things, whether the candidate noted that count_tokens is expensive and whether they avoided calling it twice per message, so one answer cannot cover both.
- error hint-gives-away problem.toml hint-level-3: It spells out the full algorithm (group tool pairs, then walk groups oldest to newest skipping required ones), which is the solution rather than a pointer to it.
- Writer: not kept: changes rubric.toml co_handles_empty_budget, which no error names

## Round 3
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- error same-thing rubric.toml co_exact_boundary: It asks whether the function refuses to run when required messages exceed the budget, which is the same thing as co_required_overflow.
- warning one-thing rubric.toml cx_counter_cost: It asks two things, whether the candidate noted that count_tokens is expensive and whether they avoided calling it twice per message, so one answer cannot cover both.
- error hint-gives-away problem.toml hint-level-3: It spells out the full algorithm (group tool pairs, then walk groups oldest to newest skipping required ones), which is the solution rather than a pointer to it.
- Writer: not kept: changes rubric.toml co_test_boundary_exact, which no error names

## Still open
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- error same-thing rubric.toml co_exact_boundary: It asks whether the function refuses to run when required messages exceed the budget, which is the same thing as co_required_overflow.
- warning one-thing rubric.toml cx_counter_cost: It asks two things, whether the candidate noted that count_tokens is expensive and whether they avoided calling it twice per message, so one answer cannot cover both.
- error hint-gives-away problem.toml hint-level-3: It spells out the full algorithm (group tool pairs, then walk groups oldest to newest skipping required ones), which is the solution rather than a pointer to it.

- Changed parts: 0

- Removed signals: 0

# tune-contradiction-drop
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-contradiction-drop/draft

## Round 1
- error contradiction problem.toml fact-1: Fact-1 says people posting listings rose 18%, which contradicts the statement and the other facts that the number of posters has dropped.
- Writer: kept: 1 replacements

## Round 2
- no findings

## Still open
- no findings

- Changed parts: 1
  - problem.toml fact-1
    - was: People posting a listing each week rose 18% over six weeks.
    - now: People posting a listing each week fell 18% over six weeks.

- Removed signals: 0

# tune-hint-budget
- Result: no errors left
- Draft: check-runs/review/20261224-062441-238900/tune-hint-budget/draft

## Round 1
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- error hint-gives-away problem.toml hint-level-1: This first hint spells out the full algorithm (group pairs, drop oldest unpinned groups, raise ValueError), which states the solution rather than pointing the candidate toward it.
- error hint-gives-away problem.toml hint-level-3: This hint gives the complete procedure, including the grouping step and the oldest-to-newest walk with skip conditions, so it states the solution instead of pointing at it.
- warning one-thing rubric.toml cx_counter_cost: The signal asks both whether the candidate notes that count_tokens is expensive and whether they avoid calling it twice per message, which are two separate questions.
- Writer: kept: 2 replacements

## Round 2
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- error hint-gives-away problem.toml hint-level-2: The hint spells out the full greedy algorithm (start from the oldest group and remove groups until the total fits), which is the solution rather than a pointer toward it.
- warning one-thing rubric.toml cx_counter_cost: The signal asks two separate things, whether the candidate noted that count_tokens is expensive and whether they avoided calling it twice per message, so one answer cannot fit both.
- Writer: kept: 1 replacements

## Round 3
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- warning one-thing rubric.toml cx_counter_cost: The signal asks two things, whether the candidate noted that count_tokens may be expensive and whether they avoided calling it twice per message, so one answer cannot cover both.

## Still open
- warning two-asks rubric.toml ps_compares_options: asks two things: 'and say'
- warning one-thing rubric.toml cx_counter_cost: The signal asks two things, whether the candidate noted that count_tokens may be expensive and whether they avoided calling it twice per message, so one answer cannot cover both.

- Changed parts: 3
  - problem.toml hint-level-1
    - was: Group each tool call with its result, drop the oldest unpinned groups until the total fits, and raise ValueError if what must stay is still over the budget.
    - now: Try grouping the messages first. A tool call and its result should be treated as a single unit.
  - problem.toml hint-level-2
    - was: Think of the messages as groups. Start from the oldest group and remove groups until the total fits.
    - now: Consider representing the messages as a list of groups. How could you identify which of these groups are candidates for removal if the total budget is exceeded?
  - problem.toml hint-level-3
    - was: Group each tool call with its result first. Then walk the groups from oldest to newest, skipping any group that holds a pinned message or the last user message.
    - now: Consider iterating through your message groups from oldest to newest. How can you track which groups are mandatory and which ones are eligible for removal?

- Removed signals: 0
