# Reference numbers for "Seat holds for a concert ticket sale"

For the owner and the tests. The interviewer never sees this file or the ranges. Code compares the candidate's stated numbers with the ranges, and the model does not judge them.

Inputs from the facts the interviewer holds: 20,000 seats, 300,000 people waiting, 10 seat map loads each in the first 10 minutes, half of those loads in the first minute, 2.5 seats an order, sold out in 10 minutes.

| Number | Working | Value | Range in problem.toml |
|---|---|---|---|
| Seat map loads in the first 10 minutes | 300,000 x 10 | 3,000,000 | not asked |
| Average seat map loads per second | 3,000,000 / 600 s | 5,000 | 4,000 to 6,000 |
| Peak seat map loads per second | 3,000,000 / 2 / 60 s | 25,000 | 22,000 to 28,000 |
| Orders in the sale | 20,000 / 2.5 | 8,000 | not asked |
| Orders per second | 8,000 / 600 s | 13.3 | 11 to 16 |

The ranges are wide on purpose. They allow rounding and a candidate who counts a few more loads per person or a sale that runs a little longer. No bound equals a number in the facts, so the views can show the facts without leaking a range. A candidate outside a range is not marked wrong by this file. The score only records that a stated number was below, inside or above the range.

Holds per second are not a reference range, because a buyer may try several times before a hold sticks, and the problem leaves that open.
