# Reference numbers for "Support agents sharing one customer case"

For the owner and the tests. The interviewer never sees this file or the ranges. Code compares the candidate's stated numbers with the ranges, and the model does not judge them.

Inputs from the facts the interviewer holds: 2,000,000 cases a month, 6 agent steps a case, 3,000 input tokens and 400 output tokens a step, peak 10 times average, first reply within 5 seconds.

| Number | Working | Value | Range in problem.toml |
|---|---|---|---|
| Average cases per second | 2,000,000 / (30 days x 86,400 s) | 0.77 | 0.7 to 0.9 |
| Average model calls per second | 0.77 x 6 | 4.6 | not asked |
| Peak model calls per second | 4.6 x 10 | 46 | 30 to 55 |
| Input tokens per case | 6 x 3,000 | 18,000 | 15,000 to 20,000 |
| Input tokens per month | 2,000,000 x 18,000 | 36 billion | 30 to 40 billion |

The ranges are wide on purpose. They allow a 28 to 31 day month, rounding, and a candidate who counts the first step as free or adds a retry. A candidate outside a range is not marked wrong by this file. The score only records that a stated number was below, inside or above the range.

Output tokens per month (2,000,000 x 6 x 400 = 4.8 billion) is not a reference range, because the problem leaves output cost open.
