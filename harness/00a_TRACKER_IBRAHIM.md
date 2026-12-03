OWNER: Ibrahim
STATUS: LIVING (the only harness files agents may edit are the two trackers; Ibrahim edits only this one)

# Tracker -- Ibrahim (Stream A: Intelligence and Decision Core)
Tick `[x]` only with evidence (PR number or command output). One checkbox per line; do not reorder (merge-conflict safety).

## Bootstrap (joint, done by the bootstrap commit)
- [x] A0.1 Repo, OWNERSHIP.yml, CODEOWNERS, ownership guard, schemas, Alembic base + `kb` branch head (`kb_0001`)
- [x] A0.2 Thin-slice stubs for kb, scorer, verdict build and answer /health /ready

## M11 Verdict Engine (harness/15)
- [x] A1.1 Decimal math, weights loader, ConfigMap reader, `/ready` validation  (evidence: PR #36; config loader + /ready 503 tested)
- [x] A1.2 Gates G1-G4 in order with numeric detail text  (evidence: PR #36; test_gates.py (order, boundaries, numeric detail))
- [x] A1.3 Weighted score `/5`, confidence formula, INSUFFICIENT path 2  (evidence: PR #36; test_thresholds_and_confidence.py)
- [x] A1.4 Floor on first five only; PIVOT both causes; weakest dimension  (evidence: PR #36; floor/PIVOT/weakest tests)
- [x] A1.5 Challenge penalty (cap 1.0) and clamping  (evidence: PR #36; challenge tests (cap 1.0, -0.1 each, clamps))
- [x] A1.6 Sensitivity: exactly 14 runs, proportional redistribution, flips list  (evidence: PR #36; 14 runs, proportional vector for startup profile)
- [x] A1.7 What-if search + `/whatif`  (evidence: PR #36; what-if example 2.0->3.0 = 73.5 stable GO; POST /whatif)
- [x] A1.8 Golden tests (a)(b)(c) at 0.05; second-profile proportional test; determinism; AST no-LLM test  (evidence: PR #36; 77 tests, golden 70.5/69.87/73.5/73.07, AST no-LLM)
- [x] A1.9 Real `services/verdict/Dockerfile`, `k8s/verdict.yaml` measured requests/limits  (evidence: docs/handover/ibrahim/resource_measurements.md; 39/39 e2e runs under load, 0 restarts)

## Rubrics + registry content (harness/18)
- [x] A2.1 Six rubric files in Guide 10 format (anchors 0-5, features, output_schema, >=1 example per level)  (evidence: PR #36; services/validators/tests/test_rubrics.py (27 tests))
- [ ] A2.2 `config/weights.yaml`, `thresholds.yaml`, `rubric_versions.yaml` final values + justification

## M6 Knowledge base (harness/09) and M6i (harness/10)
- [x] A3.1 Postgres cards/chunks/card_sources via `kb` Alembic branch; Qdrant collection `chunks`  (evidence: alembic heads kb_0002+app_0001 applied on cluster; qdrant collection chunks 7,328 points green)
- [x] A3.2 Hybrid search (dense + BM25/FTS) + cross-encoder rerank; filters date/source/niche  (evidence: filters + hybrid in services/kb; production models ran on the cluster at 12-14 s per search, not the default; docs/handover/ibrahim/production_retrieval.md)
- [x] A3.3 Card-id citations; chunk ids `card_x#cN`; freshness + coverage endpoints  (evidence: chunk-id CHECK 0 violations on cluster; /stats freshness + coverage; services/kb/tests 40 passed)
- [x] A3.4 >= 20 hand-written queries + baseline.json + gate wired (`eval/retrieval`)  (evidence: 31 queries, baseline.json recall@5 0.7812 mrr 0.9186, gate test green; ablation.json + ablation_production.json)
- [x] A3.5 Ingestion job idempotent; >= 1,500 cards from >= 3 sources; committed snapshot `data/snapshot/`  (evidence: python -m jobs.ingestion.audit: 2,151 cards, 3 sources, 14 niches>=30; cluster re-ingest added 0 / duplicates 64)
- [x] A3.6 `k8s/cronjob-ingestion.yaml` + drift hook after each run  (evidence: k8s/cronjob-ingestion.yaml; manual Job on the cluster: 2,151 cards checked in 40 s, 0 added, no stale sources; drift hook is posted when agentops exists)

## M7 Niche and trend analyst (harness/11)
- [x] A4.1 Clustering -> named niches; monthly `niche_stats`; rising/flat/saturated  (evidence: services/analyst 25 tests; cluster: 45 niches + misc, 1,080 niche_stats rows, no card without a niche)
- [x] A4.2 Gap list endpoint feeding M8 and M9  (evidence: GET /gaps live with evidence-backed gaps (>=3 evidence ids each); consumers M8/M9 integration pending)

## M9 Validation agents (harness/13)
- [x] A5.1 Four scorers in parallel, own rubric/tools/schema; evidence-or-abstain  (evidence: services/validators 59 tests; four scorers parallel, evidence-or-abstain; e2e on cluster)
- [x] A5.2 Computed features (n_sources, n_platforms, complaint_count, trend_growth, ...)  (evidence: features/compute.py unit-tested; n_sources/n_platforms/complaint_count/trend_growth)
- [x] A5.3 Gate inputs (`estimated_effort_hours`, risk blockers, duplicates from KB)  (evidence: gate_inputs in /validate-idea; e2e GO 85.0 via M11 on cluster)

## M10 + M10t Scoring model and fine-tuning (harness/14)
- [ ] A6.1 >= 300 examples, split by idea 80/20, >= 60 hand-checked and marked
- [ ] A6.2 Train LoRA/QLoRA 1B-3B; settings recorded; merge; optional GGUF; weights as release asset
- [x] A6.3 Serve `/score` `/health` `/ready`; validate -> retry once -> hosted fallback logged  (evidence: services/scorer 83 tests; rules backend live on cluster; model/hosted ladder tested with fakes only (no model or key yet))
- [ ] A6.4 Comparison table base/fine-tuned/hosted (+ one case where fine-tuning did not help)

## Joint with Salman
- [ ] J.1 Labelled set: independent labels, resolution, who-labelled-what (harness/19)
- [ ] J.2 Confusion matrices before/after; "system GO vs human NO-GO" separate class
- [ ] J.3 Merge-conflict exercise (docs/MERGE_CONFLICT_EXERCISE.md)
- [ ] J.4 Decision records >= 3, AI-usage log, contribution table signed
- [ ] J.5 Evaluator duty: Tier 2 and Tier 3 run against Salman's modules (harness/26, 27)
