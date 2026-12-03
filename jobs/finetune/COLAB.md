# Training on a free Colab T4

The repository is private, so upload a zip instead of cloning with a token.

1. Locally: `git archive -o repo.zip HEAD`
2. In Colab choose Runtime, Change runtime type, T4 GPU. Upload `repo.zip`.
3. Run these cells:

```
!unzip -q repo.zip -d repo
%cd repo
!pip install -q -U transformers peft trl datasets bitsandbytes accelerate pyyaml pydantic
!python jobs/finetune/train.py --dry-run
!python jobs/finetune/train.py --config jobs/finetune/config/qlora.yaml
!pip freeze | grep -iE "^(torch|transformers|peft|trl|datasets|bitsandbytes|accelerate)=="
!MODEL_PATH=models/scorer-lora-v1/merged python eval/finetune/evaluate.py
!cd models/scorer-lora-v1 && zip -qr ../../scorer-lora-v1.zip merged && sha256sum ../../scorer-lora-v1.zip
```

4. Download `scorer-lora-v1.zip`, `jobs/finetune/RUNS.md` and `eval/finetune/RESULTS.md`.
5. Publish the zip as release asset `scorer-lora-v1`. Write the SHA-256 to `jobs/finetune/MODEL_SHA256`. Never commit the weights.
6. Record the printed library versions in `RUNS.md`.

This procedure has not been run yet. Library versions are not pinned, so expect to adjust an argument name if `trl` has changed.
Hand-check the labels first (`data/review_queue.md`), then add `--checked-only` to the evaluation.
