Title:     Sensitivity check: exactly 14 runs with proportional weight redistribution
Status:    Accepted
Context:   Description 5.3 says weights move +-20 % with "the difference shared among the others" and the least confident score moves one point; Guide 2.3 shows `"runs": 14`. Description 5.4 reaches about 69.9 only when the freed weight is shared in proportion.
Options:   (1) share the difference equally, (2) share in proportion to the other weights, (3) renormalise all six
Decision:  Option 2. Each of 6 weights at +20 % and -20 % (12 runs) plus the least-confident score at +1 and -1 (2 runs) = 14. Other weights are multiplied by (100 - w')/(100 - w). BORDERLINE is a stability value; `verdict` never takes it.
Why:       Reproduces Description 5.4 exactly (69.87 and 73.07); equal sharing is within 0.1 on that example but diverges on other profiles (startup, demand_pain -20 %: 21.333 vs 21).
Cost:      Fourteen engine evaluations per verdict (microseconds with Decimal); sensitivity is skipped (runs 0) when a gate or the confidence rule decides before scoring.
AI use:    Formula and numbers drafted by AI, recomputed independently by us in a script before being frozen.
