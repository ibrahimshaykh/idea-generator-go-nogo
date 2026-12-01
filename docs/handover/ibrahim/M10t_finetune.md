# M10t fine-tuning pipeline: handover (Ibrahim)

**Code:** `jobs/finetune`, `eval/finetune`. **Spec:** `harness/14`. **Status: the data side is done; the human hand-check and the GPU training run are not.**

## Done (and verified)
- **Dataset** (`python jobs/finetune/build_dataset.py`): **2,319 examples** from 70 ideas (1,828 train / 491 test), all six dimensions with at least 300 examples each, 13 % abstentions. Ideas are KB cards turned into
  statements (half phrased the way a student would write them); evidence is retrieved from the KB (never the idea's own card); features come from M9's feature code. Ideas are **stratified by how many real competitors they have**
  and each dimension gets controlled variants (evidence subsets, student profiles, risk phrasings), so labels span the 0-5 scale. Coverage gaps are listed in `data/DATASET_CARD.md` and not hidden (for example no level 0 for demand_pain,
  where "no evidence" is an abstention instead).
- **Split by idea**, `sha256(idea_id) mod 100 < 80` -> train, asserted disjoint. **Zero overlap with `eval/labelled`**: the builder refuses a labelled idea by id and by normalised text, and
  `python jobs/finetune/audit_leakage.py` re-checks the committed files (also: cited ids appear in their own prompt, minimum sizes).
- **Format**: Guide 6.1.4 chat JSONL, JSON-only assistant content. The prompt is **byte-identical to the scorer's serving prompt** (a drift test compares them), so a model is never trained on one prompt and served another.
- **Training plan** (`python jobs/finetune/train.py --dry-run`): Qwen2.5-1.5B-Instruct, QLoRA r=16 alpha=32 dropout 0.05, lr 2e-4 cosine, 3 epochs, batch 4 x accumulation 4, max length 2048, seed 42; validation is split *by idea* out
  of the training ideas; 1,595 train / 233 validation / 491 held-out test, about 572k tokens per epoch, 297 optimizer steps (fits a free T4 session). Weights go to a release asset, never git.
- **Comparison harness** (`python eval/finetune/evaluate.py`): MAE, within-1, valid-JSON rate, real-evidence-id share, abstention agreement, latency p50/p95, cost per score for `rules@v1` now and for base / fine-tuned / hosted
  once they exist. 59 tests (dataset, drift, leakage, plan, review round-trip, metrics).

## Needs you (cannot be done by the agent)
1. **Hand-check at least 60 examples** (target 90, at least 10 per dimension). `jobs/finetune/data/review_queue.md` shows each idea, its evidence, the features and the draft label; fill `review_sheet.csv` (`human_score` 0-5 or
   `abstain`, `checked_by` = `ibrahim` or `salman`), then `python jobs/finetune/review.py apply && python jobs/finetune/build_dataset.py`. The draft labels come from the rule baseline (no hosted key was available), so a
   person must correct them; the queue is drawn from the test split so checked examples are never trained on.
2. **A GPU session** (Colab/Kaggle T4): `python jobs/finetune/train.py --config jobs/finetune/config/qlora.yaml`, then publish the merged model as release asset `scorer-lora-v1` and record its SHA-256 in `jobs/finetune/MODEL_SHA256`.
3. **A hosted-model key** as a Kubernetes Secret (`HOSTED_API_KEY`, `HOSTED_MODEL_NAME`) for the fallback and the hosted column. Never in git.
4. After that: `python eval/finetune/evaluate.py --checked-only`, and write `eval/finetune/error_analysis.md` with **one real case where fine-tuning did not help** (required by the spec; none can be claimed yet).

## Honest caveats
- Draft labels are rule-derived, so a model trained on them mostly learns to imitate the rules; the human corrections are what make the comparison meaningful. Until then `eval/finetune/RESULTS.md` shows the baseline agreeing
  with itself by construction and says so.
- `jobs/finetune/RUNS.md` records no run: nothing was trained.
