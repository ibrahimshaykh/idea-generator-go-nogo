# Idea Generator with Go / No-Go (CS4032): report draft

Working draft by Stream A, in the section order of `harness/24`. It moves to `docs/report/report.md` through a joint pull request.
Items marked **[pending]** have no evidence in the repository yet and must not be filled by estimate.

## 1. Summary and changes from the given architecture

The system takes a student's profile and an idea, collects evidence from a knowledge base of public product posts, scores the idea on six
dimensions, and returns GO, PIVOT, NO-GO or INSUFFICIENT_EVIDENCE. Language models may only produce scores that cite evidence. The verdict
is plain deterministic code.

All modules are on `main`. Run as local processes on 2026-12-04, Discover returned ranked ideas with verdicts through the gateway. Validate
returned INSUFFICIENT_EVIDENCE for the tested idea because the orchestrator passes evidence from one platform only
(`docs/handover/ibrahim/AUDIT_STREAM_B.md`). The cluster measurements below predate the merge of the Stream B modules.

| Change from the given architecture | Reason |
|---|---|
| `learning` is scored by the feasibility scorer | Both need the student profile |
| Qdrant for vectors, Postgres authoritative | The vector store can be rebuilt from Postgres |
| Calico as the cluster network plugin | The default minikube network does not enforce NetworkPolicy (decision 0002) |
| TF-IDF k-means instead of HDBSCAN on UMAP | Reproducible without a heavy numeric stack |
| Deployed scorer is a rule baseline | No model is trained yet (decision 0006) |
| Path ownership checks and two Alembic branches | Two members work in parallel without conflicts (decision 0001) |

**[pending]** Stream B changes (event streaming, gateway, interface).

## 2. Modules and architecture

```
browser -> UI (3000) -> gateway (8001) -> orchestrator (8002) -+-> scouts (8003) -> tools (8004) -> internet
                                                               +-> ideation (8005) / critic (8006)
                                                               +-> validators (8022) -> kb (8020), scorer (8023)
                                                               +-> verdict (8024)
analyst (8021) -> kb                 persistence (8008), agentops (8007) -> Postgres, Redis, Qdrant
```

| Module | Service or job | State |
|---|---|---|
| M6, M6i knowledge base and ingestion | `kb`, `jobs/ingestion` | Deployed |
| M7 niche and trend analyst | `analyst` | Deployed |
| M9 validation agents | `validators` | Deployed |
| M10, M10t scoring model and fine-tuning | `scorer`, `jobs/finetune` | Rule baseline deployed; training **[pending]** |
| M11 verdict engine | `verdict` | Deployed |
| M1 to M5, M8, M12, M13 | gateway, UI, persistence, orchestrator, scouts, tools, ideation, critic, agentops | On `main`; cluster run of the full set **[pending]** |
| M14 platform | workflows, Jenkins, scripts, `k8s/_shared` | See section 7 |

## 3. Verdict design

The engine uses decimal arithmetic, makes no model call (checked by `eval/audits/ast_no_llm.py`) and returns the same bytes for the same input.

1. **Gates**, in order: evidence, feasibility, risk, duplicate. The first failure decides. The duplicate gate is waived when differentiation is at least 3.
2. **Score** = sum(weight x score) / 5.
3. **Confidence** = 0.7 x mean dimension confidence + 0.3 x min(1, sources / 5). Below 0.5 the result is INSUFFICIENT_EVIDENCE.
4. **Thresholds**: GO from 70, NO-GO below 50. PIVOT lies between them, or at 70 and above when one of the first five dimensions is below 1.5.
5. **Sensitivity**: 14 runs. Each of the six weights moves by +20% and -20%, with the displaced weight redistributed in proportion, and the
   least confident score moves by +1 and -1. If any run changes the verdict, stability is BORDERLINE. BORDERLINE is never a verdict.

| Weights by goal (`config/weights.yaml`) | demand | competition | differentiation | feasibility | risk | learning |
|---|---|---|---|---|---|---|
| startup | 25 | 20 | 20 | 15 | 15 | 5 |
| portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| course project | 10 | 10 | 15 | 35 | 10 | 20 |

Each dimension has a versioned 0 to 5 rubric in `rubrics/`.

**Worked example** (golden tests in `services/verdict`): the reference idea scores 70.5, GO. Lowering the feasibility weight from 25 to 20
gives 69.87, a PIVOT run, so the card reads GO with stability BORDERLINE. Four of the 14 runs flip. Raising competition from 2 to 3 gives
73.5, with a lowest relevant run of 73.07: a stable GO.

**[pending]** Threshold tuning on the labelled set, confusion matrices before and after, the "system GO, human NO-GO" count and any weight change.

## 4. Knowledge base

2,151 cards and 7,328 chunks: Hacker News Show HN 857, GitHub 898, DEV 396. Thirteen cards are linked across platforms. A committed
snapshot (`data/snapshot/`) rebuilds the knowledge base without network access. Re-posting 64 cards added none. The analyst groups the cards
into 45 named niches plus a miscellaneous group of 22 cards. **[pending]** Card count table per niche.

Retrieval was measured on 31 queries with pooled relevance judgements (`eval/retrieval/`).

| Mode | recall@5, deployed setup | MRR | recall@5, production models | MRR |
|---|---|---|---|---|
| vector | 0.660 | 0.701 | 0.794 | 0.887 |
| keyword | 0.840 | 0.925 | 0.840 | 0.925 |
| hybrid (rank fusion) | 0.789 | 0.871 | 0.892 | 0.968 |
| hybrid with rerank | 0.781 | 0.919 | 0.913 | 0.968 |

With the production models (`bge-small-en-v1.5` and a MiniLM cross-encoder) hybrid search with reranking is best. With the deployed offline
setup (hashed embeddings, lexical rerank), plain keyword search is best. The production models took 6.5 to 14 s per search on the laptop
cluster, which made the validators time out, so the offline setup remains deployed.

## 5. Fine-tuning

| Item | Value (`jobs/finetune/data/DATASET_CARD.md`, `docs/handover/ibrahim/M10t_finetune.md`) |
|---|---|
| Examples | 2,319 from 70 ideas: 1,828 train, 491 test |
| Split | by idea, no idea in both; no overlap with the labelled set |
| Abstentions | 305 (13.2%) |
| Label source | draft labels from the rule baseline |
| Planned settings | Qwen2.5-1.5B-Instruct, QLoRA rank 16, alpha 32, dropout 0.05, learning rate 2e-4 cosine, 3 epochs, batch 4 with 4 accumulation steps |

Some score levels are thin (for example competition levels 0 and 1); the dataset card lists them.

**[pending]** At least 60 hand-checked examples (currently 0), the training run, the comparison of base, fine-tuned and hosted models, and one
case where fine-tuning did not help.

## 6. AgenticOps results

**[pending]** Traces, replay, budgets, registry, evaluation against baseline, drift report, dashboard and the four behaviour tests (Stream B).

## 7. Platform

**Pipelines.** GitHub Actions runs the pull request checks. In Jenkins, `main` failed at the Push stage because the pipeline scripts were not
executable, and the failure handler then rolled back deployments that the run had not changed. Those runs were on 2026-12-03. With fixes applied in a local, unpublished copy,
one run passed through the smoke test (GO 70.5) and one run with a deliberately wrong expected score failed and printed "nothing promoted"
(`docs/handover/ibrahim/evidence/`). `main` has since changed the pipeline. **[pending]** Repeat both runs on the current `main`.

**Kubernetes.** One manifest per service, non-root containers, startup, readiness and liveness probes, and a horizontal autoscaler on the
gateway (2 to 5 replicas). Default 1 s probe timeouts caused crash loops after cluster restarts; startup probes and 5 s timeouts fixed them.

**NetworkPolicy** (Calico): egress is denied by default and only the tool layer may reach the internet. The gateway request to the internet
fails with the policies applied and succeeds when they are deleted. **Rollout:** a non-existent image tag stalls the rollout while old pods
keep serving, and `kubectl rollout undo` restores the previous version.

**Requests and limits** were set from `kubectl top` under a sequential load of end-to-end validation runs.

| Service | Average CPU | Peak CPU | Peak memory | Request | Limit |
|---|---|---|---|---|---|
| verdict | 34m | 151m | 34Mi | 50m / 64Mi | 500m / 160Mi |
| scorer | 46m | 146m | 36Mi | 50m / 64Mi | 500m / 160Mi |
| validators | 103m | 192m | 40Mi | 100m / 96Mi | 500m / 256Mi |
| kb | 111m | 201m | 58Mi | 100m / 128Mi | 500m / 256Mi |
| analyst | 211m | 456m | 61Mi (idle) | 200m / 192Mi | 1000m / 512Mi |

The `kb` limit was later raised to 512Mi (`k8s/kb.yaml`).

## 8. Known limits and next steps

- The deployed scorer is a crude rule baseline; in one run it gave differentiation 5 to a crowded niche.
- Draft fine-tuning labels come from that baseline, so human correction is what makes the model comparison meaningful.
- All 45 niches classify as flat because the snapshot over-samples old months. About a quarter of the niche names are weak.
- Production retrieval models are too slow on the laptop cluster; the cause was not found.
- Load was measured with one sequential client only.
- Jenkins mounts the Docker socket, which is acceptable only on a development machine.
- The labelled set has about 40 ideas **[pending]**, so tuned thresholds will be indicative.
