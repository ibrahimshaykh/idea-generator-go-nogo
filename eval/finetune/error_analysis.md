# Where fine-tuning did not help (harness/14)

Published model `scorer-lora-v1`, run on 2026-12-10 over the 60 human-checked test examples (`eval/finetune/RESULTS.md`).
Compared answer by answer with the rule baseline against the human label, the fine-tuned model was **worse on 18 examples,
better on 5, and the same on 37**. The two cases below are its real outputs.

## 1. It scores when it should abstain

Dimension `differentiation`. Idea (start): "Google Translate Who? The Only Translator You'll Ever Need, Powered by Neural Ne..."
Features: `n_competitors_compared=0`

| Source | Output |
|---|---|
| Human label | abstain: the features differentiation needs are missing |
| `rules@v1` | abstain |
| fine-tuned | `score 4.0, confidence 0.87`, "little differentiation" |

No competitor was compared, so there is nothing to judge. The model still gives a confident score, and its reason
("little differentiation") contradicts its own high score.

## 2. It quotes the arithmetic and ignores it

Dimension `feasibility`. Idea (start): "I want to build prefect is a workflow orchestration framework ... for students."
Features: `available_hours=24.0 estimated_effort_hours=43.2 hours_margin_ratio=0.5556`

| Source | Output |
|---|---|
| Human label | `score 1.0` |
| `rules@v1` | `score 1.0` |
| fine-tuned | `score 5.0, confidence 0.87`, reason "hours margin ratio 0.56" |

The project needs almost twice the time available. The model repeats that ratio as its reason and gives the best possible score.

## Likely reasons (not tested)

- The training labels were generated from the rules, and the model learned the shape of the answers (including the fixed
  confidence 0.87) better than the numeric thresholds behind them.
- Training overfitted: validation loss rose after step 50 (`jobs/finetune/RUNS.md`).
- A 1.5B model is weak at comparing numbers.

## Consequence

The deployed application keeps `rules@v1` as the scorer. The fine-tuned model is published and evaluated, but it is not
good enough to replace the baseline.
