# Training on a free Colab T4

Open [colab_train.ipynb in Colab](https://colab.research.google.com/github/ibrahimshaykh/idea-generator-go-nogo/blob/ibrahim/colab-training/jobs/finetune/colab_train.ipynb).
After this branch is merged, replace the branch name in the link and in the first cell with `main`.

The notebook trains the model, compares it with the base model and the rule baseline, exports a q8_0 GGUF (the scorer loads GGUF
through `llama-cpp-python`; q8_0 also fits the 2 GB limit of a release asset), and writes the SHA-256 of the zip.

Afterwards:

1. Commit `jobs/finetune/MODEL_SHA256`, `jobs/finetune/RUNS.md` and `eval/finetune/RESULTS.md` from `results.zip`.
2. Put the library versions from `versions.txt` into `RUNS.md`.
3. Set `MODEL_URL` and `MODEL_SHA256` in `k8s/job-model-import.yaml`. Never commit the weights.

The comparison uses the hand-checked labels only when at least 60 exist; otherwise it states that the labels are drafts.

This procedure has not been run yet. Library versions are not pinned, so expect to adjust an argument name if `trl` has changed.
