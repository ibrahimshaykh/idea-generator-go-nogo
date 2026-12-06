# Training on a free Colab T4

Open [colab_train.ipynb in Colab](https://colab.research.google.com/github/ibrahimshaykh/idea-generator-go-nogo/blob/main/jobs/finetune/colab_train.ipynb).
To evaluate the already published model without training, open
[colab_eval.ipynb in Colab](https://colab.research.google.com/github/ibrahimshaykh/idea-generator-go-nogo/blob/main/jobs/finetune/colab_eval.ipynb).

The notebook trains the model, exports a q8_0 GGUF (the scorer loads GGUF through `llama-cpp-python`; q8_0 also fits the 2 GB
limit of a release asset), and only then compares it with the base model and the rule baseline.

1. Download `/content/scorer-lora-v1.zip` as soon as it appears. A free runtime can disconnect at any time.
2. Publish it as release asset `scorer-lora-v1`.
3. After the last cell, download `/content/results.zip` and commit `jobs/finetune/MODEL_SHA256`, `jobs/finetune/RUNS.md` and
   `eval/finetune/RESULTS.md` from it. Put the library versions from `versions.txt` into `RUNS.md`.
4. Set `MODEL_URL` and `MODEL_SHA256` in `k8s/job-model-import.yaml`. Never commit the weights.

The comparison uses the hand-checked labels only when at least 60 exist; otherwise it states that the labels are drafts.

Library versions are not pinned: expect to adjust an argument name when `transformers` or `trl` changes.
