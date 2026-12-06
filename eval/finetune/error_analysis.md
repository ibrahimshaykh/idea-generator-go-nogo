# Where fine-tuning did not help (harness/14)

First run of 2026-12-05 (`jobs/finetune/RUNS.md`); its weights were lost, so these are not outputs of the published model. Cases were collected by `eval/finetune/failures.py` on the held-out test split:
the first three of each kind in file order, so they are examples and not a random sample. **The labels are drafts from
`rules@v1`, not human judgements.** No invalid output turned up among the examples walked.

## 1. The arithmetic is quoted and ignored

Dimension `feasibility`. Idea (start): kotaemon: An open-source RAG-based tool for chatting with your documents.

Features: `available_hours=60.0 compute_fit=1.0 estimated_effort_hours=36.0 hours_margin_ratio=1.6667 skill_match_ratio=0.5`

| Model | Output |
|---|---|
| `rules@v1` (the draft label) | `{"score": 5.0, "confidence": 0.87, "evidence_ids": ["card_c695a7b5f300#c1", "card_058d1b0ea5be#c0", "card_107b80bbf57f#c1"], "reason": "hours margin ratio 1.67 (evidence: card_c695a7b5f300#c1, card_058d1b0ea5be#c0, card_107b80bbf57f#c1)"}` |
| fine-tuned | `{"score": 2.0, "confidence": 0.87, "evidence_ids": ["card_c695a7b5f300#c1", "card_058d1b0ea5be#c0", "card_107b80bbf57f#c1"], "reason": "hours margin ratio 1.67 (evidence: card_c695a7b5f300#c1, card_058d1b0ea5be#c0, card_107b80bbf57f#c1)"}` |
| base | not captured for this example; its valid-JSON rate over the whole test split was 0.0 |
| hosted | not run (no API key) |

The feature says there is 1.67 times the time needed, and the model repeats that ratio as its reason, yet scores 2 where the rule gives 5.
The likely cause is that the model learned the shape of the reason text but not the mapping from the number to the score.

## 2. One source scored as strong demand

Dimension `demand_pain`. Idea (start): kotaemon: An open-source RAG-based tool for chatting with your documents.

Features: `complaint_count=0 n_platforms=1 n_sources=1`

| Model | Output |
|---|---|
| `rules@v1` (the draft label) | `{"score": 1.0, "confidence": 0.52, "evidence_ids": ["card_c695a7b5f300#c1"], "reason": "a single mention of the problem (evidence: card_c695a7b5f300#c1)"}` |
| fine-tuned | `{"score": 4.0, "confidence": 0.87, "evidence_ids": ["card_c695a7b5f300#c1"], "reason": "one single source (card_c695a7b5f300#c1)"}` |
| base | not captured for this example; its valid-JSON rate over the whole test split was 0.0 |
| hosted | not run (no API key) |

The reason says there is a single source, and the score is 4 where the rule gives 1. The same mismatch between reason and score as in case 1.

## 3. Scoring when it should abstain

Dimension `differentiation`. Idea (start): Google Translate Who? The Only Translator You’ll Ever Need, Powered by Neural Ne: This is a submission for the

Features: `n_competitors_compared=0`

| Model | Output |
|---|---|
| `rules@v1` (the draft label) | `{"score": null, "confidence": 0.0, "evidence_ids": [], "reason": "abstained: the features differentiation needs are missing", "abstained": true}` |
| fine-tuned | `{"score": 4.0, "confidence": 0.87, "evidence_ids": ["card_94d1b538383a#c0", "card_7404ebea24e5#c0", "card_995e831836d9#c0"], "reason": "little evidence for differentiation (evidence: card_94d1b538383a#c0, card_7404ebea24e5#c0, card_995e831836d9#c0)"}` |
| base | not captured for this example; its valid-JSON rate over the whole test split was 0.0 |
| hosted | not run (no API key) |

No competitor was compared (`n_competitors_compared=0`), so the feature the rubric needs is missing. The model still scores 4 with
confidence 0.87 and cites cards that were supplied but do not measure differentiation. The other two cases of this kind that were
collected show the same idea and the same answer. This is the most harmful failure: the evidence gate depends on abstention.
The scorer service therefore now abstains before calling any model when the features the rubric needs are missing.

## Likely reasons and next steps

* Early stopping kept the step-50 checkpoint (about half an epoch): validation loss rose from 1.749 to 3.043 afterwards.
* All the answers above that give a score report confidence 0.87, so the confidence is not informative.
* To try next: a lower learning rate or fewer LoRA target modules, more distinct ideas in the training split, and evaluation on
  at least 60 human-checked labels.
