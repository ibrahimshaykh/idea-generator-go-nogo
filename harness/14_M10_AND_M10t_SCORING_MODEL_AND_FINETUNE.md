OWNER: Ibrahim
STATUS: FROZEN
MODULE: M10 Scoring Model server -- `services/scorer/` (8023, DNS `scorer`); M10t Fine-tuning pipeline -- `jobs/finetune/`, `eval/finetune/`
SOURCES: Description M10, M10t; Guide 6.1-6.3, 10, 12

# M10 and M10t -- fine-tuned scorer and its pipeline

## Must have (verbatim)
M10: At least 300 training examples, at least 60 checked by hand. Fallback to a hosted model. Comparison of base, fine-tuned and hosted models. M10t: Data, scripts and documented commands in the repository. Fine-tuned **1B to 3B** model (LoRA or QLoRA) **in its own container**.

Purpose (Guide 6): not a smarter model than a hosted one; a **cheaper, faster, more consistent** model that follows the rubric format and evidence rule.

## M10t -- build the dataset (`jobs/finetune/`)
1. **Collect >= 300 (idea, evidence, dimension) examples** from the KB, covering **all six dimensions** (>= 40 each) and **all score levels 0-5** (>= 5 per level per dimension where the data allows; document gaps). Ideas = KB cards turned into idea statements (+ student-style variants), evidence = M6 retrieval for that idea.
2. **Draft labels with a hosted model under the rubric** (`rubric_version` recorded), then **hand-check and fix >= 60** examples (we target 90, >= 10 per dimension): field `checked: true`, `checked_by: ibrahim|salman`, `original_label` kept for audit. `jobs/finetune/data/checked_ids.json` lists them; **evaluation uses exactly those**.
3. **Split by IDEA, never by row**: group by `idea_id`; deterministic 80/20 split (`sha256(idea_id) mod 100 < 80` -> train). The test split must contain >= 60 checked examples (if the checked ones are all in test, still fine: they are never trained on). Script asserts `set(train.idea_id) & set(test.idea_id) == {}` and writes `split_report.json`.
4. **NEVER train on the Section-10 labelled set** (`eval/labelled/**`): `jobs/finetune/build_dataset.py` loads `eval/labelled/idea_ids.txt` and **refuses to emit** any example whose `idea_id` or normalised idea text matches it; also asserts no card used to build the labelled ideas' text is a training idea (leak audit, Tier-3).
5. **JSONL exactly as Guide 6.1.4**, one object per line:
```json
{"messages":[
 {"role":"system","content":"Score the idea on demand_pain using rubric demand_pain@v1. Reply with JSON only."},
 {"role":"user","content":"IDEA: ... EVIDENCE: [card_8f21#c2] ... [card_77a1#c0] ..."},
 {"role":"assistant","content":"{\"score\": 3.5, \"confidence\": 0.7, \"evidence_ids\": [\"card_8f21#c2\"], \"reason\": \"...\"}"}]}
```
Assistant content is JSON ONLY, parseable, with ids that appear in the user message; abstentions are included as training examples (`"abstained": true`) for evidence-less inputs (>= 10 %). Files: `jobs/finetune/data/{train,test}.jsonl`, `data/` is small text (< 5 MB) and committed.
6. Train/test set metadata (`jobs/finetune/data/DATASET_CARD.md`): counts per dimension and level, checked count, split report, leak audit result.

## M10t -- train and serve
* Base model: **Qwen2.5-1.5B-Instruct** (Apache-2.0; fallback Llama-3.2-1B / Qwen2.5-3B). **LoRA or QLoRA** with Hugging Face **PEFT + TRL (SFTTrainer)** or **Unsloth**, on a free GPU (Colab/Kaggle T4): `jobs/finetune/train.py` + `notebooks` runnable as `python jobs/finetune/train.py --config jobs/finetune/config/qlora.yaml`.
* Start: r=16, alpha=32, dropout 0.05, target `q,k,v,o,gate,up,down`, lr 2e-4 cosine, 3 epochs, per-device batch 4 x grad-accum 4, max length 2048, seed 42; **watch validation loss, stop at the best epoch**. **Record rank, learning rate, epochs, batch size (and seed, base model hash, dataset hash) in `jobs/finetune/RUNS.md`** for every run -- the report quotes them.
* **Merge the adapter** into the base (`merge_and_unload`), optionally **quantise to GGUF** (`llama.cpp convert + Q4_K_M`) to run on CPU.
* **Never commit large weights.** Merged model / GGUF are published as a **GitHub release asset** (or registry) `scorer-lora-v1`; `k8s/job-model-import.yaml` (Ibrahim) is a Job that downloads and checksum-verifies it into the `models` PVC (SHA-256 recorded in `jobs/finetune/MODEL_SHA256`). `.gitignore` already blocks `*.gguf`, `*.safetensors`, `models/`.
* **Serve in its own container** (`services/scorer`, FastAPI + llama-cpp-python or transformers on CPU): `POST /score`, `GET /health`, `GET /ready` (model loaded). Own image `scorer:<sha>` (separate from everything else), requests/limits from `kubectl top`.

## M10 runtime behaviour: validate, retry once, fall back (logged)
`/score` input `{rubric, idea, evidence[], features?, profile?}`:
1. Build the Guide 6.1.4 messages; generate with the fine-tuned model (temperature 0, max 300 tokens).
2. **Validate the output against the schema** (`score` 0-5, `confidence` 0-1, `evidence_ids` subset of the supplied ids and non-empty unless `abstained`, `reason` string).
3. Invalid -> **retry once** (same prompt + "Reply with valid JSON only"); still invalid -> **fall back to the hosted model** (`HOSTED_MODEL_NAME`, key from Secret) and **log the fallback** (trace `kind:llm_call, model:"hosted@...", error:"fallback:invalid_json"`, metric `model_fallback_total{model}`), response `model` field says which model answered. A hosted failure too -> abstain.
4. Never returns a verdict or any word about GO/NO-GO (the model scores a dimension only).

## M10t -- evaluation (Guide 6.3), `eval/finetune/`
Run **base model, fine-tuned model, hosted model** on the hand-checked test examples (same prompts). One table (`eval/finetune/RESULTS.md`, copied to the report):
| Metric | Base | Fine-tuned | Hosted |
|---|---|---|---|
| Agreement with human score: **MAE** | | | |
| Share **within 1 point** | | | |
| **Valid-JSON rate** | | | |
| **Share of real evidence ids** (ids present in the supplied evidence / ids cited) | | | |
| **Latency** per score (p50/p95, ms) | | | |
| **Cost** per score (USD; local = compute-hour estimate) | | | |
Plus **one documented case where fine-tuning did NOT help**, with the example, outputs of all three models, and the reason (e.g. rare score-5 `risk` examples: the model regresses to the mean; or competition with evidence of 1 card). Honest numbers only; `eval/finetune/error_analysis.md`.

## Tests
dataset builder: split-by-idea property test (random seeds), no overlap with `eval/labelled`, JSONL schema, >= 300 total and >= 60 `checked:true`, levels/dimension coverage report; server: invalid-JSON -> retry -> fallback path with fake models, fabricated evidence id rejected, abstain path, `/ready` false until model loaded, response time budget; negative test that the server module contains no code path returning a verdict.

## Done when
`DATASET_CARD.md` shows >= 300 / >= 60 checked and zero leakage; RUNS.md has settings; release asset checksum verified by the Job; comparison table filled with real numbers incl. the failure case; scorer pod Ready on the cluster.
