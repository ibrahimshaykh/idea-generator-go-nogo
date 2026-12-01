# Fine-tuning runs (harness/14)

Every real run appends an entry below (`train.py` does it): base model and seed, LoRA rank, alpha and dropout, learning rate, epochs, batch size and gradient
accumulation, the example counts per split, and the SHA-256 of the dataset files. The report quotes these values, so they are recorded by the script and never typed by hand.

**No run has been made yet.** Training needs a GPU session (a free Colab or Kaggle T4 is enough for a 1.5B model with QLoRA) and a hand-checked evaluation set (the
review queue in `data/review_queue.md` needs at least 60 human-checked examples first). Status of the prerequisites:

| Prerequisite | Status |
|---|---|
| Dataset of at least 300 examples, split by idea, zero overlap with `eval/labelled` | done (`python jobs/finetune/audit_leakage.py`) |
| At least 60 examples checked by hand | **pending a human** (0 of 60; queue of 90 prepared) |
| `python jobs/finetune/train.py --dry-run` plan | done (settings, token budget, dataset hashes) |
| Training run, merged weights, release asset `scorer-lora-v1` and its SHA-256 | not done (needs the GPU session) |
