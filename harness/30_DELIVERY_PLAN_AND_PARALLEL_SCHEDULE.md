OWNER: JOINT
STATUS: FROZEN
SOURCES: Description 6; Guide 4.2, 12 (#8); harness/29

# 30 -- Delivery plan and parallel schedule

Assumption: 8 working weeks from 2026-12-01 (Week 1 = 2026-12-01..07, Week 8 ends 2027-01-25). **If the GCR deadline differs, shift the whole table; the order and dependencies do not change.** Two swimlanes: **A = Ibrahim**, **B = Salman**. Every PR needs the 8 required checks (harness/21) and the other member's review. Branch names `feat/<module>-<what>` (owned paths) or `joint/<what>` (frozen/joint paths). Joint sessions: **Tue and Fri** 30 min stand-up (dependencies, stub swaps), plus the named long sessions below. **Every blocking dependency is resolved by a stub (harness/29 section 5), never a wait.**

## Milestones and demo-able definitions of done
| Week | Milestone | Demo-able DoD |
|---|---|---|
| 1 | M0 Foundations + thin slice **(done at bootstrap, verified here)** | clone -> `make cluster && make deploy && make thin-slice` prints `SMOKE OK`; main protected; guard blocks a rogue-dir PR |
| 2 | M1 Contracts live | M11 golden tests green; gateway auth+profile; KB schema + 300 cards in; UI skeleton with component tests |
| 3 | M2 Vertical Validate | Validate one idea end-to-end on k8s with real KB evidence, real scorers (hosted), real M11 card |
| 4 | M3 Safety + data | M5 + NetworkPolicy test; >= 1,500 cards; retrieval baseline; budgets stop+approve; **merge-conflict exercise (Fri joint session)** |
| 5 | M4 Discover + fine-tune data | Discover returns ranked ideas with gap evidence; dataset >= 300 / >= 60 checked; AgenticOps traces + replay |
| 6 | M5 Model + evaluation | fine-tuned scorer serving; comparison table; labelled set done; evaluation Job; dashboard |
| 7 | M6 Tuning + hardening | threshold tuning (before/after); Tier 2-3 pass; Jenkins nightly; measured requests/limits; screenshots |
| 8 | M7 Submission | Tier 4 pass; report <= 10 pages; contribution table signed; README fresh-clone test |

## Week-by-week issues (create as GitHub issues; label `stream-a` / `stream-b` / `joint`)
| ID | Wk | Owner | Issue | Branch | Target PR title | Extra required evidence |
|---|---|---|---|---|---|---|
| J-0 | 1 | joint | Verify bootstrap: both clone, run `make thin-slice`, read harness 01-04, confirm logins in OWNERSHIP.yml | `joint/verify-bootstrap` | `joint: set salman login` | `scripts/set_login.sh` PR |
| J-1 | 1 | joint | Protect main + required checks (Settings), add Salman | - | - | screenshot 01 |
| A-1 | 2 | Ibrahim | M11 engine core: Decimal, config loader, gates G1-G4 | `feat/verdict-gates` | `feat(verdict): add gates in order` | tests A11 |
| A-2 | 2 | Ibrahim | M11 score/confidence/floor/PIVOT/challenge | `feat/verdict-scoring` | `feat(verdict): weighted score and confidence` | A1,A6-A10 |
| A-3 | 2 | Ibrahim | M11 sensitivity (14 runs) + what-if + golden tests | `feat/verdict-sensitivity` | `feat(verdict): sensitivity and what-if` | A2-A5,A12,A13 |
| A-4 | 2 | Ibrahim | `kb` real service: schema, chunking, hybrid search skeleton, `/ingest` | `feat/kb-search` | `feat(kb): hybrid search with rerank` | chunk-id property test |
| B-1 | 2 | Salman | M1 gateway: auth, profile, validation, rate limits, error envelope | `feat/gateway-auth-profile` | `feat(gateway): auth and profile` | |
| B-2 | 2 | Salman | M2 persistence: layered service, `app_0002` migration, cache keys | `feat/persistence-cache-keys` | `feat(persistence): versioned cache keys` | negative test #2 |
| B-3 | 2 | Salman | UI skeleton + runtime config + component tests wired | `feat/ui-skeleton` | `feat(ui): profile form and verdict card` | `ui-component-tests` real |
| A-5 | 3 | Ibrahim | M6i ingestion pipeline + dedupe + first 300 cards via snapshot | `feat/ingestion-pipeline` | `feat(ingestion): idempotent ingestion` | double-run adds 0 |
| A-6 | 3 | Ibrahim | M9 four scorers (hosted model first) + features + abstain | `feat/validators-scorers` | `feat(validators): four parallel scorers` | |
| A-7 | 3 | Ibrahim | Six rubric files v1 + registry index | `feat/rubrics-v1` | `feat(rubrics): six dimension rubrics` | rubric test |
| B-4 | 3 | Salman | M3 orchestrator Validate state machine, parallelism, retries/timeouts | `feat/orchestrator-validate` | `feat(orchestrator): validate workflow` | table tests |
| B-5 | 3 | Salman | M13 trace store + `/trace` + SSE events in gateway | `feat/agentops-trace` | `feat(agentops): trace store` | |
| B-6 | 3 | Salman | Real Dockerfiles/manifests for B services; measured requests/limits start | `feat/k8s-b-services` | `feat(k8s): salman services` | `manifest-validation` |
| A-8 | 4 | Ibrahim | M6i >= 1,500 cards, snapshot committed, audit script | `feat/ingestion-1500` | `feat(ingestion): 1500 cards and snapshot` | audit JSON |
| A-9 | 4 | Ibrahim | Retrieval: 20+ queries, baseline, ablation, gate | `feat/retrieval-gate` | `feat(retrieval): baseline and gate` | screenshot 20 |
| A-10 | 4 | Ibrahim | M7 niches, series, gaps | `feat/analyst-niches` | `feat(analyst): niches and gaps` | |
| B-7 | 4 | Salman | M4 scouts (3 sources) + M5 tool layer + sanitiser | `feat/scouts-and-tools` | `feat(tools): allow-list, robots, sanitiser` | corpus 100 % |
| B-8 | 4 | Salman | NetworkPolicy test on Calico; budgets in M3+M5; approval flow | `feat/budgets-approval` | `feat(orchestrator): budget stop and approval` | screenshot 10 |
| J-2 | 4 | joint | **Merge-conflict exercise** (Fri session) | `joint/conflict-a` / `joint/conflict-b` | `joint: conflict exercise A/B` | screenshot 02 |
| A-11 | 5 | Ibrahim | Fine-tune dataset >= 300, split by idea, >= 60 checked, leakage audit | `feat/finetune-dataset` | `feat(finetune): dataset and leakage audit` | DATASET_CARD |
| A-12 | 5 | Ibrahim | M10 scorer server + validation/retry/fallback | `feat/scorer-server` | `feat(scorer): score endpoint with fallback` | |
| B-9 | 5 | Salman | M8 debate loop (cap 3) + M12 critic/guards | `feat/ideation-debate` | `feat(ideation): debate loop` | |
| B-10 | 5 | Salman | Discover workflow end-to-end + UI Discover/Run view/approval | `feat/discover-e2e` | `feat(orchestrator): discover workflow` | |
| B-11 | 5 | Salman | Replay command + registry + behaviour fixtures | `feat/agentops-replay` | `feat(agentops): replay and registry` | 4 tests |
| A-13 | 6 | Ibrahim | Train LoRA, merge, release asset, model-import Job | `feat/finetune-train` | `feat(finetune): train and import` | RUNS.md |
| A-14 | 6 | Ibrahim | Comparison table + failure case | `docs/finetune-eval` | `docs(finetune): comparison table` | screenshot 21 |
| B-12 | 6 | Salman | Evaluation harness, Job, drift report, dashboard | `feat/agentops-eval-drift` | `feat(agentops): evaluation and drift` | screenshots 17-19 |
| J-3 | 6 | joint | **Labelled set**: independent labels -> resolve | `joint/labelled-set` | `joint: labelled verdict set` | kappa |
| B-13 | 7 | Salman | Jenkins container, credential, polling, nightly eval, green+red runs | `feat/jenkins-nightly` | `ci(jenkins): nightly evaluation` | screenshots 05/06 |
| J-4 | 7 | joint | **Threshold tuning** (before/after matrices) | `joint/tuning` | `joint: tuned thresholds w2` | dangerous-GO |
| A-15 | 7 | Ibrahim | Final M11 values in ConfigMap + weights justification; Tier 2/3 fixes | `feat/verdict-final-config` | `feat(verdict): tuned configuration` | |
| B-14 | 7 | Salman | Rollout/rollback demo, HPA, measure resources, screenshots 07-09 | `chore/k8s-measure` | `chore(k8s): measured requests and limits` | |
| J-5 | 8 | joint | Report, README, decision records, AI log, contribution table, Tier 4 audit | `joint/submission` | `joint: submission pack` | harness/28 |

## Critical path
`M11 engine (A-1..A-3)` -> `M9 scorers (A-6) + rubrics (A-7)` -> `orchestrator Validate (B-4)` -> `UI verdict card (B-3)` -> `Discover (B-10)` -> `labelled set (J-3)` -> `tuning (J-4)` -> `report (J-5)`. Parallel side-path: `ingestion (A-5, A-8)` -> `retrieval gate (A-9)` -> `fine-tune dataset (A-11)` -> `train (A-13)` -> `comparison (A-14)`. Everything on the path has a stub so no one waits.

## Two highest-risk items per side and fallbacks
| Side | Risk | Fallback |
|---|---|---|
| Ibrahim | 1. **Fine-tuning (A-11/A-13)**: free GPU quota/time, label quality | start dataset in Week 3; train on Kaggle T4 + Colab as backup; if the fine-tuned model underperforms, still ship it with the honest table and use the hosted fallback in production (allowed by M10); keep 1.5B base, drop to 1B if OOM |
| Ibrahim | 2. **>= 1,500 cards from >= 3 sources (A-8)**: API keys/rate limits | begin Week 3; GitHub + HN need no approval (largest volume); if Reddit/PH keys are slow, use YC directory (robots-respecting) as third source; snapshot guarantees offline |
| Salman | 1. **Platform on a laptop: Calico/Jenkins/RAM (B-6, B-8, B-13)** | thin slice already proves it in Week 1; if RAM < 16 GB, run `minikube --memory=6144` with only needed pods and scale replicas to 1; fallback CNI Cilium; Jenkins can run on the same Docker with polling |
| Salman | 2. **Orchestrator + SSE + budgets complexity (B-4, B-8)** | state machine is pure and table-tested; if SSE is unstable, fall back to polling `GET /runs/{id}` while keeping the same event payloads; budgets enforced in Redis counters first, approval UI second |
