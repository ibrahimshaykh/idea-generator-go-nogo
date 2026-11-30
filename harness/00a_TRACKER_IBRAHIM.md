OWNER: Ibrahim
STATUS: LIVING (the only harness files agents may edit are the two trackers; Ibrahim edits only this one)

# Tracker -- Ibrahim (Stream A: Intelligence and Decision Core)
Tick `[x]` only with evidence (PR number or command output). One checkbox per line; do not reorder (merge-conflict safety).

## Bootstrap (joint, done by the bootstrap commit)
- [x] A0.1 Repo, OWNERSHIP.yml, CODEOWNERS, ownership guard, schemas, Alembic base + `kb` branch head (`kb_0001`)
- [x] A0.2 Thin-slice stubs for kb, scorer, verdict build and answer /health /ready

## M11 Verdict Engine (harness/15)
- [ ] A1.1 Decimal math, weights loader, ConfigMap reader, `/ready` validation
- [ ] A1.2 Gates G1-G4 in order with numeric detail text
- [ ] A1.3 Weighted score `/5`, confidence formula, INSUFFICIENT path 2
- [ ] A1.4 Floor on first five only; PIVOT both causes; weakest dimension
- [ ] A1.5 Challenge penalty (cap 1.0) and clamping
- [ ] A1.6 Sensitivity: exactly 14 runs, proportional redistribution, flips list
- [ ] A1.7 What-if search + `/whatif`
- [ ] A1.8 Golden tests (a)(b)(c) at 0.05; second-profile proportional test; determinism; AST no-LLM test
- [ ] A1.9 Real `services/verdict/Dockerfile`, `k8s/verdict.yaml` measured requests/limits

## Rubrics + registry content (harness/18)
- [ ] A2.1 Six rubric files in Guide 10 format (anchors 0-5, features, output_schema, >=1 example per level)
- [ ] A2.2 `config/weights.yaml`, `thresholds.yaml`, `rubric_versions.yaml` final values + justification

## M6 Knowledge base (harness/09) and M6i (harness/10)
- [ ] A3.1 Postgres cards/chunks/card_sources via `kb` Alembic branch; Qdrant collection `chunks`
- [ ] A3.2 Hybrid search (dense + BM25/FTS) + cross-encoder rerank; filters date/source/niche
- [ ] A3.3 Card-id citations; chunk ids `card_x#cN`; freshness + coverage endpoints
- [ ] A3.4 >= 20 hand-written queries + baseline.json + gate wired (`eval/retrieval`)
- [ ] A3.5 Ingestion job idempotent; >= 1,500 cards from >= 3 sources; committed snapshot `data/snapshot/`
- [ ] A3.6 `k8s/cronjob-ingestion.yaml` + drift hook after each run

## M7 Niche and trend analyst (harness/11)
- [ ] A4.1 Clustering -> named niches; monthly `niche_stats`; rising/flat/saturated
- [ ] A4.2 Gap list endpoint feeding M8 and M9

## M9 Validation agents (harness/13)
- [ ] A5.1 Four scorers in parallel, own rubric/tools/schema; evidence-or-abstain
- [ ] A5.2 Computed features (n_sources, n_platforms, complaint_count, trend_growth, ...)
- [ ] A5.3 Gate inputs (`estimated_effort_hours`, risk blockers, duplicates from KB)

## M10 + M10t Scoring model and fine-tuning (harness/14)
- [ ] A6.1 >= 300 examples, split by idea 80/20, >= 60 hand-checked and marked
- [ ] A6.2 Train LoRA/QLoRA 1B-3B; settings recorded; merge; optional GGUF; weights as release asset
- [ ] A6.3 Serve `/score` `/health` `/ready`; validate -> retry once -> hosted fallback logged
- [ ] A6.4 Comparison table base/fine-tuned/hosted (+ one case where fine-tuning did not help)

## Joint with Salman
- [ ] J.1 Labelled set: independent labels, resolution, who-labelled-what (harness/19)
- [ ] J.2 Confusion matrices before/after; "system GO vs human NO-GO" separate class
- [ ] J.3 Merge-conflict exercise (docs/MERGE_CONFLICT_EXERCISE.md)
- [ ] J.4 Decision records >= 3, AI-usage log, contribution table signed
- [ ] J.5 Evaluator duty: Tier 2 and Tier 3 run against Salman's modules (harness/26, 27)
