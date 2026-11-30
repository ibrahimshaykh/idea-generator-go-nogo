OWNER: Ibrahim
STATUS: FROZEN
MODULE: M6i Ingestion jobs -- `jobs/ingestion/`, `data/snapshot/`, `k8s/cronjob-ingestion.yaml`
SOURCES: Description M6i; Guide 5, 7 (drift), Figure 1 (ingestion_runs)

# M6i -- Ingestion (>= 1,500 cards from >= 3 sources)

## Must have (verbatim)
Repeatable without duplicates. At least 1,500 cards from at least 3 sources.

## Pipeline (`python -m jobs.ingestion --source hn|github|producthunt|reddit|snapshot [--limit N]`)
`fetched page/record (via M4+M5, or snapshot file) -> clean -> map to IdeaCard -> dedupe -> chunk -> embed -> index (Postgres + Qdrant) -> record ingestion_runs row -> freshness check -> drift report`.
1. **Clean**: strip markup, normalise whitespace/Unicode, drop records with < 40 chars of text, remove emails/phones (no private data, Guide 5).
2. **Dedupe (repeatable without duplicates)**: `cards.dedupe_key = sha256(canonical_url)` (lower-case host, strip `utm_*`, fragment, trailing slash; for GitHub use `owner/repo`; for HN `item?id=`) with a UNIQUE constraint; second layer = near-duplicate check on `name` + MinHash(5-gram, Jaccard >= 0.9) within the same source. Upsert semantic: `INSERT ... ON CONFLICT (dedupe_key) DO UPDATE SET text=..., fetched_at=...` only when text changed (and re-chunk); otherwise count as `dropped`. **Running the job twice adds 0 cards** (Tier-2 test: count before == count after second run).
3. **Cross-source linking**: the same product found on two platforms becomes ONE card with two `card_sources` rows (matching on normalised `name` + Jaccard >= 0.8 on one_liner) -- this is what makes "independent sources on >= 2 platforms" computable.
4. **Chunk/embed/index**: harness/09 rules; indexing is batched (64) and idempotent by chunk id.
5. `ingestion_runs(run_id, source, added, dropped, started_at, finished_at)`; the job exits non-zero if `added+dropped == 0` for a source expected to have data (surfaced by drift report).

## Volume and sources
Target **>= 1,800 cards** (margin over 1,500) from **>= 3 sources on >= 2 platforms**, e.g. Hacker News (Show HN / Ask HN) ~700, GitHub (topic searches, READMEs) ~700, Product Hunt or Reddit ~400, YC directory optional. Niche coverage: >= 12 niches with >= 30 cards each (M7). Acceptance counts are measured by `python -m jobs.ingestion.audit` printing JSON: `{cards, per_source, per_platform, per_niche, duplicate_url_keys:0, cards_without_url:0}`.

## Committed snapshot (never depend on a live website)
* `data/snapshot/cards.jsonl` (one `IdeaCard` per line, already cleaned; size budget < 10 MB; split into `cards-0001.jsonl.gz` parts if larger) + `data/snapshot/MANIFEST.json` `{count, per_source, sha256, created_at, tool_versions}`.
* `python -m jobs.ingestion --source snapshot` rebuilds the **entire KB from the snapshot with no network**; CI, retrieval gate, evaluation and demo all use it.
* Snapshot refresh is a deliberate PR (`chore(data): refresh snapshot`) with the manifest diff; it never includes keys, user data or raw HTML.
* Every card keeps `source` and `url`; the report credits sources.

## CronJob (`k8s/cronjob-ingestion.yaml`)
Daily `30 3 * * *` `ingestion` image, `concurrencyPolicy: Forbid`, `restartPolicy: OnFailure`, runs scouts' staged output through the pipeline, then **freshness check** (`GET kb:8020/stats`) and **drift report** hook (M13 `POST /drift`), bumps `kb_index_version` (invalidates retrieval cache).

## Tests
dedupe by URL variants (utm, trailing slash, http/https), idempotent double-run, near-duplicate merge, cross-platform linking, malformed record skipped and counted, snapshot rebuild equals counts in MANIFEST, PII scrubber, audit thresholds (>= 1,500 / >= 3 sources / >= 2 platforms) as the Tier-2 test.

## Done when
`audit` meets all thresholds on the cluster DB; snapshot committed with manifest; second run adds 0; CronJob listed and one manual `kubectl create job --from=cronjob/ingestion` succeeds.
