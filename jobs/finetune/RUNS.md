# Fine-tuning runs (harness/14)

Every real run appends an entry below (`train.py` does it): base model and seed, LoRA rank, alpha and dropout, learning rate, epochs, batch size and gradient
accumulation, the example counts per split, and the SHA-256 of the dataset files. The report quotes these values, so they are recorded by the script and never typed by hand.

Two runs exist (below). The published model is the second one, and it has no comparison yet. The hand-checked evaluation set is still missing, so its comparison uses draft labels. Status of the prerequisites:

| Prerequisite | Status |
|---|---|
| Dataset of at least 300 examples, split by idea, zero overlap with `eval/labelled` | done (`python jobs/finetune/audit_leakage.py`) |
| At least 60 examples checked by hand | done: 60 of 60 in the test split (`jobs/finetune/data/meta.jsonl`; `audit_leakage.py` reports `hand_check_done: true`) |
| `python jobs/finetune/train.py --dry-run` plan | done (settings, token budget, dataset hashes) |
| Training run, merged weights, SHA-256 of the exported zip (`MODEL_SHA256`) | done (Colab T4, 2026-12-05) |
| Release asset `scorer-lora-v1` | published (second run), asset digest matches `MODEL_SHA256` |
| Comparison of the published model on the 60 hand-checked rows | done for rules vs fine-tuned (2026-12-10, `eval/finetune/RESULTS.md`); base and hosted not run |

## Run 2026-12-05 09:56 UTC: trained

- base model: `Qwen/Qwen2.5-1.5B-Instruct`, seed 42
- LoRA rank 16, alpha 32, dropout 0.05
- learning rate 0.0002, epochs 3, batch size 4 x grad-accum 4
- examples: 1595 train / 233 validation (by idea) / 491 held-out test
- dataset sha256: train `8adc0b1a2477f4ae...`, test `0e964b06d1a01eb4...`
- library versions: accelerate==1.16.0, bitsandbytes==0.50.2, datasets==5.2.0, peft==0.22.0, torch==2.14.1+cu130, transformers==5.26.0, trl==1.19.0
- early stopping ended the run at step 200 of 300; validation loss was 1.749 (step 50), 2.538 (step 100), 2.887 (step 150), 3.043 (step 200),
  so the saved model is the step-50 checkpoint (about half an epoch) and later steps overfitted
- export: GGUF q8_0, zip of 1,646,572,892 bytes
- the test file was regenerated afterwards when the 60 hand-checked labels were merged (test sha256 now `42c643baf78ba750...`); the train file is unchanged (`8adc0b1a2477f4ae...`), so both runs trained on the same data. This run's numbers used the old draft-label test file
- the weights of this run were lost when the Colab runtime disconnected before they were saved; only its result files survive

## Run 2026-12-05, exported 13:49 UTC: trained and published (entry typed from the notebook output)

- same notebook settings, seed and dataset as the run above
- library versions: accelerate==1.16.0, bitsandbytes==0.50.2, datasets==5.2.0, peft==0.22.0, torch==2.14.1+cu130, transformers==5.26.0, trl==1.19.0
- early stopping ended the run at step 200; validation loss was 1.749 (step 50) and 2.56 (step 100), train loss 0.6189, so this run overfitted too
- export: GGUF q8_0, zip of 1,646,572,892 bytes, SHA-256 in `MODEL_SHA256`
- release asset: `scorer-lora-v1/scorer-lora-v1.zip`
- comparison: **not recorded**. The runtime disconnected at about 14:59 UTC while the fine-tuned model was being evaluated
