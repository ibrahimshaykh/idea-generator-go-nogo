# Weights, thresholds and rubric versions (A2.2, A-15)

**Status: starting values from the specification. Not tuned yet**, because tuning needs the joint labelled set (J.1).

| Setting | Value | Reason |
|---|---|---|
| Weights `startup` | 25/20/20/15/15/5 | Market evidence matters most for a startup goal |
| Weights `portfolio` | 15/15/15/25/10/20 | Finishing the build and learning matter more than the market |
| Weights `course_project` | 10/10/15/35/10/20 | A fixed deadline makes feasibility dominant |
| `T_go` / `T_no` | 70 / 50 | Description 5.3 |
| `floor` | 1.5, first five dimensions | A weak core dimension must not be hidden by the average. `learning` is exempt |
| `confidence_min` | 0.5 | Below this the engine returns `INSUFFICIENT_EVIDENCE` |
| Sensitivity | 14 runs, weights +-20 %, score +-1 | Decision record 0003 |

Dimension order in the weights: demand_pain, competition, differentiation, feasibility, risk, learning. Each row sums to 100.

## How to finish A2.2
Run the labelled set through the engine, compare confusion matrices for `T_go`, `T_no` and `floor`, and record the final values here.
Count "system GO, human NO-GO" separately.
