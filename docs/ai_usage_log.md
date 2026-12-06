# AI-usage log (Guide 11.2) -- OWNER: JOINT

What AI wrote, what we changed, and why. Add one row per significant AI-assisted change (members may first collect rows in `docs/handover/<name>/ai_usage.md` and merge them here in the weekly joint PR).

| Date | Tool | What you asked for | What you changed | Why |
|---|---|---|---|---|
| 2026-12-01 | Claude Code (Claude Sonnet 5.5) | Bootstrap: 30-file harness, OWNERSHIP lock + guard, schemas, Alembic branches, thin-slice stubs, k8s manifests, CI/Jenkins | Ibrahim reviews every generated file before the first push; estimates in harness/29 and the weeks in harness/30 to be adjusted by both members at the first joint session | AI drafted the structure from the two PDFs; people own the numbers, dates and every line |
| 2026-12-01 | Claude Code | M11 verdict engine, Decimal math, gates, sensitivity and golden tests (70.5 / 69.87 / 73.5 / 73.07) | **To be filled by Ibrahim after review** | AI drafted; golden values come from the spec worked example |
| 2026-12-01 | Claude Code | M6 knowledge base, ingestion (HN, GitHub, DEV), retrieval evaluation on 31 queries | **To be filled by Ibrahim after review** | AI drafted; queries and relevance judgements are ours |
| 2026-12-02 | Claude Code | M7 analyst, M9 validators, M10 scorer ladder, fine-tuning dataset builder | **To be filled by Ibrahim after review** | Draft labels come from the `rules@v1` baseline; 60 were hand-checked later |
| 2026-12-03 | Claude Code | Resource measurement, probe fix, production retrieval attempt | **To be filled by Ibrahim after review** | Measured with `kubectl top`; probe timeouts raised after crash loops |
| 2026-12-03 | Codex | M2 persistence, versioned cache keys, app history-index migration | Added cache and layering tests and a Postgres + Redis integration test | Verification recorded in `docs/handover/salman/ai_usage.md` |
| 2026-12-03 | Codex | M1 JWT auth, gateway API, orchestration, SSE progress, React client | Gateway and workflow tests, real M11 integration, Node 20 component tests | Same file |
| 2026-12-03 | Codex | M5 controlled fetch + injection sanitiser, M4 on-demand and scheduled scouts (HN, GitHub, Reddit) | 24 sanitiser corpus cases, parser tests, partial-run circuit breaker test | Same file |
| 2026-12-04 | Codex | M12 evidence rails, M8 bounded ideation, M13 traces, replay, registry, drift, dashboard, evaluation | Four behaviour replay tests, evaluation scoring, manifest and registry validation | Same file |
| 2026-12-04 | Codex | Audit fixes: single-platform evidence, same-input verdict caching, ingestion routes, scout budget errors | Replayed the audited request; hosted scorer usage accounting remains open | Same file |
| 2026-12-05 | Claude Code / Colab notebook | QLoRA training of Qwen2.5-1.5B-Instruct and GGUF export (`scorer-lora-v1`) | **To be filled by Ibrahim**: settings are in `jobs/finetune/RUNS.md` | Both runs overfit; comparison still to be recorded |
| 2026-12-06 | Claude Code | Merged the two hand-review sheets (60 examples, 30 per member), rebuilt dataset metadata, drafted `docs/report/report.md` with PREDICTED numbers, contribution table and this log | Predicted numbers are marked and must be replaced by measured ones | Honesty: no figure may be submitted unmeasured |
| 2026-12-06 | Claude Code | Drafted 44 labelled ideas and AI-drafted verdict labels (`eval/labelled/labels_salman.jsonl`), the tuning scripts, and a local scoring run | Labels are AI-drafted and NOT yet reviewed by a member; Ibrahim's independent file is still missing | Labelled set must be reviewed and labelled by both members before tuning results are used |
