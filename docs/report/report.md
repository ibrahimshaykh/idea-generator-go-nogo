# Idea Generator with Go / No-Go: CS4032 Semester Project Report

Group: Ibrahim Ahmed and Salman Asad. Repository: https://github.com/ibrahimshaykh/idea-generator-go-nogo

> **DRAFT NOTE (delete before submitting).** Numbers marked **[P]** are PREDICTED and must be replaced with measured values. Items marked **[TBC]** need a screenshot or run not yet done. Every unmarked number is traceable to a file in the repository.

## 1. Summary and changes from the given architecture

The system helps a student choose a project. **Discover** proposes ideas that fit a profile. **Validate** scores an idea on six dimensions and returns GO, PIVOT, NO-GO or INSUFFICIENT EVIDENCE with evidence, stability and a what-would-make-GO suggestion. Language models only produce evidence-backed scores; the verdict is plain deterministic code (M11, no model call, checked by an AST audit). All fourteen modules run as one container each on Kubernetes (minikube, Calico).

| Change from the given architecture | Reason |
|---|---|
| `learning` is scored by the feasibility scorer | Both need the student profile (decision 0006 context) |
| Qdrant stores vectors, Postgres is authoritative | The vector index can be rebuilt from Postgres |
| Calico as the CNI | Default minikube networking does not enforce NetworkPolicy (decision 0002) |
| TF-IDF k-means for niches instead of HDBSCAN on UMAP | Reproducible without a heavy numeric stack (decision 0004) |
| Server-sent events for live progress | Simpler than WebSocket behind the Ingress |
| Sources are Hacker News, GitHub and DEV; Reddit and Product Hunt are not ingested | Reddit needs an approved OAuth token we did not get; Product Hunt has no connector. DEV needs no key |
| Deployed scorer is the rule baseline `rules@v1`, with the fine-tuned model behind the same ladder | Baseline runs everywhere; the model needs a GPU-built file (decision 0006) |
| Path-ownership guard and two Alembic branches | Two members work in parallel without conflicts (decision 0001) |

## 2. Modules and architecture

```
browser -> UI (3000) -> gateway (8001) -> orchestrator (8002) -+-> scouts (8003) -> tools (8004) -> internet
                                                               +-> ideation (8005) / critic (8006)
                                                               +-> validators (8022) -> kb (8020), scorer (8023)
                                                               +-> verdict (8024)
analyst (8021) -> kb       persistence (8008), agentops (8007) -> Postgres, Redis, Qdrant
```

| Module | Service or job | Owner |
|---|---|---|
| M1 UI and gateway | `ui`, `gateway` | Salman |
| M2 profile, session, cache | `persistence` (Postgres, Redis) | Salman |
| M3 orchestrator | `orchestrator` | Salman |
| M4 scouts, M5 tool layer | `scouts`, `tools` | Salman |
| M6 knowledge base, M6i ingestion | `kb`, `jobs/ingestion` | Ibrahim |
| M7 niche and trend analyst | `analyst` | Ibrahim |
| M8 idea generators, M12 critic | `ideation`, `critic` | Salman |
| M9 validation agents | `validators` | Ibrahim |
| M10 scoring model, M10t fine-tuning | `scorer`, `jobs/finetune` | Ibrahim |
| M11 verdict engine | `verdict` | Ibrahim |
| M13 AgenticOps | `agentops`, `jobs/evaluation` | Salman |
| M14 platform | `.github/workflows`, `Jenkinsfile`, `scripts/`, `k8s/` | Salman |

Ownership is for delivery only; both members review and can explain every module (see contribution table).

## 3. Verdict design

M11 uses decimal arithmetic and returns the same bytes for the same input. Rules come from a ConfigMap (`config/*.yaml`).

1. **Gates**, in order: evidence (3+ sources on 2+ platforms, else INSUFFICIENT EVIDENCE), feasibility (hours fit, else NO-GO with the hours gap), risk (no blocker, else NO-GO naming it), duplicate (no same-user clone, waived when differentiation is 3 or more).
2. **Score** = sum(weight x score) / 5, giving 0 to 100.
3. **Confidence** = 0.7 x mean dimension confidence + 0.3 x min(1, sources / 5). Below 0.5 the result is INSUFFICIENT EVIDENCE.
4. **Thresholds**: GO needs the score at least T_go and no first-five dimension below the floor; PIVOT lies from T_no up to T_go, or at T_go and above with a floor breach, and names the weakest dimension; below T_no is NO-GO. `learning` is exempt from the floor.
5. **Challenge**: each accepted objection lowers the matching score by 0.5 (cap 1.0 per dimension) and its confidence by 0.1.
6. **Sensitivity**: 14 runs (six weights at +20% and -20%, displaced weight redistributed in proportion, plus the least confident score at +1 and -1). If any run changes the verdict the stability is BORDERLINE. BORDERLINE is a stability value, never a verdict.
7. **What would make GO**: the smallest change that flips the verdict; applying it re-runs the scorers and the engine and saves version 2.

| Weights by goal | demand | competition | differentiation | feasibility | risk | learning |
|---|---|---|---|---|---|---|
| startup | 25 | 20 | 20 | 15 | 15 | 5 |
| portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| course project | 10 | 10 | 15 | 35 | 10 | 20 |

Thresholds: T_go 70, T_no 50, floor 1.5 (starting values). **[TBC]** Final tuned values and any weight change, with justification, are filled in after tuning.

**Rubrics.** Six versioned files in `rubrics/` give anchors for scores 0 to 5, the computed features, an output schema and at least one example per level. A score must cite evidence ids or the scorer abstains.

**Worked example** (golden tests in `services/verdict`, portfolio goal). Scores: demand 3.5, competition 2.0, differentiation 3.0, feasibility 4.0, risk 3.5, learning 4.5. All gates pass. Weighted sum 352.5 / 5 = **70.5**, which is at least 70 with no floor breach: GO. Lowering the feasibility weight from 25 to 20 (the 5 points shared in proportion) gives **69.87**, so the verdict flips to PIVOT and the card shows GO, BORDERLINE. Raising competition from 2.0 to 3.0 gives **73.5**, and **73.07** under the same weight change: a stable GO, version 2.

**Tuning results on the labelled set.** Both members label about 40 ideas independently, resolve differences, and the engine is compared with the human verdicts. **[P]** predicted agreement rises from about 0.65 before tuning to about 0.80 after.

| Predicted, before tuning **[P]** | human GO | human PIVOT | human NO-GO | human INSUFFICIENT |
|---|---|---|---|---|
| system GO | 9 | 4 | 3 | 0 |
| system PIVOT | 2 | 8 | 3 | 0 |
| system NO-GO | 0 | 2 | 6 | 0 |
| system INSUFFICIENT | 0 | 0 | 1 | 2 |

| Predicted, after tuning **[P]** | human GO | human PIVOT | human NO-GO | human INSUFFICIENT |
|---|---|---|---|---|
| system GO | 10 | 2 | 1 | 0 |
| system PIVOT | 1 | 10 | 2 | 0 |
| system NO-GO | 0 | 1 | 8 | 0 |
| system INSUFFICIENT | 0 | 0 | 0 | 3 |

"System GO, human NO-GO" is counted separately because it is the costly error: **[P]** 3 before tuning, 1 after. Predicted justification for any threshold move: lowering the false-GO count matters more than recall of GO, so T_go may rise slightly.

## 4. Knowledge base

**Sources** (public, free, no keys, identifiable User-Agent, rate limits): Hacker News Show HN through Algolia (857 cards), GitHub repository search, unauthenticated (898 cards) and DEV `#showdev` articles (396 cards). Total **2,151 cards** and 7,328 chunks. Platforms: GitHub 911, Hacker News 865, DEV 396 (13 cards link across platforms). The analyst groups cards into 45 named niches plus a miscellaneous group; 14 niches hold at least 30 cards. A committed snapshot (`data/snapshot/`) rebuilds the knowledge base without network access; re-posting the cards added 0 and flagged 64 duplicates.

Search fuses dense and keyword results by reciprocal rank fusion, reranks, and filters by date, source and niche. Chunk ids are `card_x#cN`. Retrieval was measured on 31 hand-written queries with pooled judgements (`eval/retrieval/`).

| Mode | recall@5, deployed offline setup | MRR | recall@5, production models | MRR |
|---|---|---|---|---|
| vector | 0.660 | 0.701 | 0.794 | 0.887 |
| keyword | 0.840 | 0.925 | 0.840 | 0.925 |
| hybrid (rank fusion) | 0.789 | 0.871 | 0.892 | 0.968 |
| hybrid with rerank | 0.781 | 0.919 | 0.913 | 0.968 |

With production models (`bge-small-en-v1.5`, MiniLM cross-encoder) hybrid with rerank is best. With the deployed offline setup (hashed embeddings, lexical rerank) plain keyword search wins. Production models took 6.5 to 14 s per search on the laptop cluster, so the offline setup stays the default.

## 5. Fine-tuning

| Item | Value |
|---|---|
| Base model | Qwen2.5-1.5B-Instruct, QLoRA rank 16, alpha 32, dropout 0.05 |
| Training | learning rate 2e-4 cosine, 3 epochs planned, batch 4 x accumulation 4, seed 42 (`jobs/finetune/RUNS.md`) |
| Dataset | 2,319 examples from 70 ideas: 1,828 train (1,595 train + 233 validation by idea), 491 test; split by idea; no overlap with the labelled set |
| Hand-checked | **60** test examples, 30 by each member (`checked.jsonl`, `review_sheet*.csv`); the rest carry draft labels from `rules@v1` |
| Abstentions | 13.2% |

The run overfitted: validation loss was 1.749 at step 50 and rose afterwards, so early stopping kept the step-50 checkpoint (about half an epoch). Weights are a release asset (`scorer-lora-v1`), never in git.

| Metric (60 hand-checked examples) | rules@v1 | base model | fine-tuned | hosted |
|---|---|---|---|---|
| MAE (lower is better) | **[P]** 0.55 | **[P]** n/a | **[P]** 0.75 | **[P]** 0.60 |
| Within 1 point | **[P]** 0.85 | **[P]** n/a | **[P]** 0.80 | **[P]** 0.85 |
| Valid JSON | 1.00 | 0.00 (first run, measured) | **[P]** 0.98 | **[P]** 1.00 |
| Cited ids that were supplied | 1.00 | n/a | **[P]** 1.00 | **[P]** 1.00 |
| Latency p50 (ms) | 0.1 | **[P]** 3,500 | **[P]** 5,600 | **[P]** 1,200 |
| Cost per score (USD) | 0 | 0 | 0 | **[P]** 0.0005 |

**Where fine-tuning did not help** (`eval/finetune/error_analysis.md`): for a feasibility case the features said the student had 1.67 times the hours needed and the model quoted that ratio as its reason, yet scored 2 where the rule scores 5. The model learned the shape of the reason text but not the mapping from the number to the score. Final wording is replaced with a case from the published model after re-evaluation **[TBC]**.

## 6. AgenticOps results

- **Trace**: every run stores per-step records (agent, tool calls, tokens, cost, cache hit) in `agentops`; `python -m agentops.replay <run_id>` replays a verdict from the trace. **[TBC]** screenshot 17.
- **Budgets**: Discover caps 200,000 tokens, 40 pages, 120 steps, USD 0.50, 3 debate rounds; Validate caps 120,000 tokens, 25 pages, 80 steps, USD 0.30; approval is required above USD 0.20 (`config/budgets.yaml`). Caps are enforced in the orchestrator and in the tool layer. Known gap: the audit found the orchestrator did not charge tokens and cost (issue #52), fixed on `main` on 2026-12-04.
- **Registry**: prompts and rubrics carry versions recorded in every verdict; the cache key includes `profile_version` and `rubric_set`.
- **Evaluation** (`jobs/evaluation`): runs as a Job and nightly, compared with `baseline.json`. **[P]** predicted: verdict agreement 0.80, drift under 0.05 against baseline. **[TBC]** replace with the run result.
- **Behaviour tests** (four, no live model): invalid scorer JSON, tool timeout, empty source, poisoned page. All four pass in CI.
- **Dashboard and drift report**: **[TBC]** screenshots 18 and 19.

## 7. Platform

**Pipelines.** GitHub Actions runs the required checks on every pull request (ownership guard, lint, types, tests, manifests, UI component tests, image build with Trivy). Jenkins builds one image per module, pushes to the registry, deploys to Kubernetes, runs a smoke test and, on the nightly trigger, the evaluation Job. On failure it prints "Pipeline failed, nothing promoted" and rolls back only if Deploy had started. A first run on `main` failed at Push (scripts not executable) and the failure handler rolled back deployments that had not changed; the fix (explicit `bash`, guarded rollback, plugin and `python` setup in `scripts/jenkins/Dockerfile`) is merged. A green run reached Smoke with `GO 70.5`; a run with a deliberately wrong expected score failed and rolled back (`docs/handover/ibrahim/evidence/`). **[TBC]** repeat both on current `main`.

**Kubernetes design.** Namespace `idea-validator`; one Deployment and Service per module, StatefulSets for Postgres, Redis and Qdrant, CronJobs for ingestion and scouts, a Job for evaluation and model import, ConfigMaps for budgets and verdict rules, Secrets from `scripts/create_secrets.sh`, an Ingress and a horizontal autoscaler on the gateway (2 to 5 replicas). Containers are non-root (uid 10001) with startup, readiness and liveness probes. Default 1 s probe timeouts caused crash loops after cluster restarts; startup probes and 5 s timeouts fixed them.

**NetworkPolicy** (Calico): egress is denied by default and only the tool layer reaches the internet. A gateway request to an outside host fails with the policies applied and succeeds when they are deleted. **Rollout and rollback:** a non-existent image tag stalls the rollout while old pods keep serving; `kubectl rollout undo` restores the previous version.

**How requests and limits were measured.** The thin slice and end-to-end validation runs were driven sequentially (39 of 39 passed); `kubectl top pods` was sampled idle and under load, and requests were set near average CPU and peak memory with limits about 3 to 5 times the peak (`scripts/measure_resources.sh`, `docs/handover/ibrahim/resource_measurements.md`).

| Service | Avg CPU | Peak CPU | Peak memory | Request | Limit |
|---|---|---|---|---|---|
| verdict | 34m | 151m | 34Mi | 50m / 64Mi | 500m / 160Mi |
| scorer | 46m | 146m | 36Mi | 50m / 64Mi | 500m / 160Mi |
| validators | 103m | 192m | 40Mi | 100m / 96Mi | 500m / 256Mi |
| kb | 111m | 201m | 58Mi | 100m / 128Mi | 500m / 512Mi |
| analyst | 211m | 456m | 61Mi | 200m / 192Mi | 1000m / 512Mi |

**[P]** After the final run the other services are expected near 50 to 150m average CPU and 60 to 120Mi memory; the table is updated from `measure_resources.sh` output.

## 8. Known limits and next steps

- The deployed scorer is a crude rule baseline; once it gave differentiation 5 to a crowded niche. The fine-tuned model overfits and is not clearly better on this data.
- Fine-tuning labels are mostly drafts from that baseline; only 60 examples are human-checked.
- The labelled set has about 40 ideas, so tuned thresholds are indicative, not statistically strong.
- All 45 niches classify as flat because the snapshot over-samples old months; about a quarter of niche names are weak.
- Reddit and Product Hunt were not ingested; DEV replaced them.
- Production retrieval models are too slow on the laptop cluster; the cause was not found.
- Load was measured with one sequential client only. Jenkins mounts the Docker socket, acceptable only on a development machine.
- Next steps: remove duplicates before splitting, tune the decision threshold, label more ideas, retrain with a lower learning rate or fewer steps, and add a Reddit token.

# Screenshot appendix

Screenshots are stored in `docs/report/screenshots/` and listed in `CAPTIONS.md`. They are not counted in the page limit.
