OWNER: JOINT
STATUS: FROZEN
SOURCES: Description Sections 1-6 (Project.pdf), Guide Sections 1-12 (Project_Guide.pdf) -> `docs/spec/`

# 01 -- Requirements traceability (every row: requirement -> path/endpoint -> test id -> owner)
Test ids: `T1.x` = harness/25, `T2.x` = 26, `T3.x` = 27, `T4.x` = 28 sections; `UT:` = unit test path.

## A. User stories U1-U10 ("Done when")
| ID | Done when | Endpoint / file | Test | Owner |
|---|---|---|---|---|
| U1 | profile stored, editable, changes later recommendations | `POST /auth/*`, `GET/PUT /profile`; `profiles.profile_version`; cache key `p{ver}` | UT: `services/persistence/tests/test_profile_version.py`; T3-C2 | Salman |
| U2 | ranked ideas each with verdict + short reason | `POST /discover` -> `result.ideas[]` | T4-A12; UT: orchestrator discover | Salman |
| U3 | screen shows running agent, tool calls, spend live | SSE `/runs/{id}/events`; UI RunProgress | UT: gateway SSE; UI test RunProgress | Salman |
| U4 | cost stated, waits before going over budget | `approval_required` event; `POST /runs/{id}/approve`; M12 `/guard/action` | UT: budget stop tests; T3-F | Salman |
| U5 | only questions that change the result, then verdict card | `POST /validate`, `/runs/{id}/answer`; harness/04 s6 | UT: clarify-only-if-changes | Salman |
| U6 | card: verdict, gates, six scores with evidence links, weights, confidence, stability | `Verdict` model; UI VerdictCard | UT: UI VerdictCard; schema | Salman/Ibrahim |
| U7 | "what would make GO" -> apply -> version 2 by the engine | M11 `/whatif`; `POST /ideas/{id}/whatif` | T2-A13; UT: re-run only changed | Ibrahim/Salman |
| U8 | Challenge re-checks claim vs evidence; defends or removes | `POST /ideas/{id}/challenge`; M12 `/check` | UT: critic challenge flow | Salman |
| U9 | history + versions + two-idea compare on six dimensions | `GET /ideas`, `/ideas/{id}/versions`, `/compare` | UT: gateway history/compare | Salman |
| U10 | INSUFFICIENT EVIDENCE says what was missing, no guess | `gate_detail.evidence`; UI card variant | UT: `test_gate_order`, UI variant | Ibrahim/Salman |
| 2+ | same idea, different verdict per student | profile in gate G2 and weights | UT: 200 h vs 20 h fixture | Ibrahim |

## B. Modules -- every "Must have" cell
| ID | Must have (verbatim) | Spec | Evidence/test | Owner |
|---|---|---|---|---|
| M1 | API address set at runtime, login, rate limits, input validation, component tests | harness/05 | UI runtime `config.js`; gateway 429/422; Vitest | Salman |
| M2 | Migrations. Cache keys include profile and rubric versions. Cache hits are visible. Layered backend | harness/06 | alembic heads=2; T3-C; `X-Cache` | Salman |
| M3 | Parallel agents, retries and timeouts, stop at budget and ask the user, re-run only what changed, every decision traced | harness/07 | state-machine tests; T3-F | Salman |
| M4 | >= 3 sources; CronJob and on demand; per-source rate limits and failure handling; internet only through M5 | harness/08 | scout parsers/failure matrix; `kubectl get cronjob` | Salman |
| M5 | connectors, domain allow-list, rate limits, robots.txt, cache, sanitiser, NetworkPolicy | harness/08, 23 | corpus 100 %; `netpol_test.sh` | Salman |
| M6 | hybrid + rerank; filters date/source/niche; card ids; freshness+coverage; >= 20 hand-written queries | harness/09 | `eval/retrieval`; T2-C | Ibrahim |
| M6i | repeatable without duplicates; >= 1,500 cards from >= 3 sources | harness/10 | audit; T2-B | Ibrahim |
| M7 | named niches, monthly time series, gaps feeding M8 and M9 | harness/11 | analyst tests | Ibrahim |
| M8 | limited debate rounds (3), every idea cites gap evidence, defeated ideas dropped | harness/12 | T3-G; clone/hours tests | Salman |
| M9 | four scorers parallel, own rubric/tools/schema; features+judgment; evidence or abstain | harness/13 | T2-E; abstain test | Ibrahim |
| M10 | fine-tuned 1B-3B LoRA/QLoRA own container; >= 300 ex, >= 60 hand-checked; hosted fallback; base vs fine-tuned vs hosted | harness/14 | T2-D; RESULTS.md | Ibrahim |
| M10t | data, scripts, documented commands | harness/14 | `jobs/finetune/README`; T3-B | Ibrahim |
| M11 | plain code no LLM; same in = same out; rules in ConfigMap; unit tests every gate/threshold/sensitivity/what-if | harness/15 | T2-A; T3-A | Ibrahim |
| M12 | claim check; injection defence; input rail; approval above budget | harness/16 | corpus; challenge | Salman |
| M13 | tracing per run, budgets, registry, evaluation harness, drift, dashboard | harness/17 | T3-H; Job | Salman |
| M14 | protected main + PRs, Actions every PR, Jenkins delivery, one image per module, Kubernetes rollout/rollback | harness/02, 20-23 | T4-A | Salman |

## C. Section 5 rules (verdict)
| Rule | Where specified | Test |
|---|---|---|
| Model never outputs the verdict; M11 decides | 15 s0; 27-A3 | T3-A |
| Six dimensions 0-5 + confidence 0-1 + evidence ids; features + judgment; versioned rubric | 18, 13 | rubric test |
| Gates in order evidence -> feasibility -> risk -> duplicate; outcomes (INSUFFICIENT / NO-GO hours gap / NO-GO blocker / NO-GO product); duplicate unless differentiation >= 3 inclusive | 15 s3 S2 | T2-A11 |
| Weighted score = sum(w*s)/5 (weights sum 100) | 15 S3 | T2-A1, A12 |
| Weight presets 25/20/20/15/15/5, 15/15/15/25/10/20, 10/10/15/35/10/20 (justify changes) | 18 s3, `config/weights.yaml` | weights test |
| T_go 70, T_no 50, floor 1.5 on first five only; PIVOT both causes names weakest; < T_no NO-GO | 15 S5-S6 | T2-A6,A7 |
| Confidence = 0.7*mean + 0.3*min(1,n/5); < 0.5 INSUFFICIENT (second path, after score before T_go) | 15 S4 | T2-A9 |
| Challenge -0.5 (cap -1.0) score, -0.1 confidence; unsupported discarded | 15 S1 | T2-A10 |
| Sensitivity: 6 weights +-20% (proportional) + least-confident +-1 = 14 runs; BORDERLINE stability + what flips it | 15 S7 | T2-A2..A5 |
| What would make GO: smallest change; apply creates new version | 15 S8; 07 | T2-A13 |
| Worked example 5.4 (70.5 / 69.87 / 73.5 / 73.07) | 15 s4 | T2-A1..A3 |
| BORDERLINE is stability not verdict | 03, 15 | T2-A8 |

## D. Section 6 (submission)
| Item | Spec | Owner |
|---|---|---|
| Repository incl. Dockerfiles, workflows, Jenkinsfile, k8s/, fine-tuning data+scripts, rubrics, evaluation sets, README | harness/24 s1 | joint |
| Report PDF <= 10 pages, 8 sections incl. before/after confusion matrices, worked example | harness/24 s2, 19 | joint |
| Screenshots with captions (21-item list) | harness/24 s3 | joint |
| AI-usage log + >= 3 decision records | harness/24 s4 | joint |
| Contribution table signed, matches git | harness/24 s5, `docs/contribution_table.md` | joint |

## E. Guide Sections 2-12
| Guide | Requirement | Where |
|---|---|---|
| 2 | schemas defined once, all I/O validated, schema files in repo; Figure 1 tables; Redis keys with TTL; files on volumes | harness/03; `schemas/` |
| 2.1-2.3 | IdeaCard/Profile/Evidence/DimensionScore/Verdict/TraceRecord exact fields | `schemas/models.py` |
| 3 | every endpoint + `/health` `/ready` | harness/04 |
| 4.1 | repo layout | harness/02 s1 |
| 4.2 | protected main, one issue per task, conventional commits, deliberate conflict | harness/02; `docs/MERGE_CONFLICT_EXERCISE.md` |
| 4.3 | Docker+kubectl+local k8s with enforcing CNI; compose dev only; env/ConfigMaps; `.env.example`; README | harness/02 s5, 20, 23 |
| 4.4 | Dockerfile pattern: multi-stage, non-root, pinned, `.dockerignore`, SHA tag, >= 6 images, scanned | harness/20 |
| 5 | official APIs, robots.txt, rate limits, User-Agent, no logins/private data, credit sources, snapshot, fetched text is data | harness/08, 10, 16 |
| 6.1-6.3 | dataset, split by idea, JSONL format, train/serve, fallback, evaluation table + failure case | harness/14 |
| 7 | tracing, replay, budgets, registry, evaluation, drift, dashboard, 4 behaviour tests | harness/17 |
| 8.1-8.2 | Actions jobs; Jenkins stages, kubeconfig credential, SCM polling | harness/21, 22 |
| 9.1-9.3 | k8s objects, probes/requests/limits, HPA, NetworkPolicy + test | harness/23 |
| 10 | labelled set, confusion matrix, tuning, dangerous-GO class, ConfigMap, before/after, no overfit; rubric file format | harness/19, 18 |
| 11.1-11.2 | decision record + AI-usage log + contribution table templates | harness/24 s4-5 |
| 12 | eight common mistakes as asserted negative tests | harness/27 s J |
