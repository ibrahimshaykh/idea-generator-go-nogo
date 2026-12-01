# M7 niche and trend analyst: handover (Ibrahim)

**Service:** `services/analyst` (port 8021, `http://analyst:8021`). **Spec:** `harness/11`. Deployed and Ready on the cluster.

## What it does
Reads every card from Postgres, forms **named niches**, builds a **24-month series** per niche (explicit zeros), classifies each niche **rising / flat / saturated**, and mines a
**gap list** of recurring complaints. It writes `niches`, `niche_stats` and `cards.niche` / `cards.niche_tags` (replacing the keyword tags the ingestion job assigned) and tells the KB to
reload through `POST kb/admin/reload`. Same cards in, same niches, names and gap ids out.

On the cluster now: **45 niches plus `misc`** (22 cards), 1,080 monthly rows, no card without a niche, no orphaned foreign key. All 45 classify as `flat` on this data (see limits).

## API
`GET /niches?status=rising|flat|saturated`, `GET /niches/{id}` (series, terms, top cards), `GET /gaps?niche=&limit=` (each gap: `gap_id`, `niche`, `description`, `kind`, `evidence_ids` (at least 3), `support`),
`GET /features?niche=` (for M9: `n_competitors_in_niche`, `saturation`, `trend_growth`, `funding_median_usd`), `POST /recompute` (202, idempotent), `/health`, `/ready` (503 while computing or failed; `empty: true`
when no niche could be formed). The first computation runs in the background at start-up and takes about 3 minutes for 2,151 cards on the small cluster.
**M8 must cite `gap_id`s.** Evidence ids are headline chunks `card_x#c0`, which always exist because a card's `problem` sentences are part of that chunk.

## Method and deviations (be honest in the report)
- **Clustering:** deterministic spherical k-means on TF-IDF vectors (fixed seed), merge of near-identical clusters under a size cap (no niche may exceed 20 % of all cards, with a floor of three times the minimum size), clusters
  under 15 cards go to `misc`. **The spec says HDBSCAN on UMAP-reduced embeddings**; that needs a heavy numeric stack in the image, and pure-Python TF-IDF k-means was enough for a reproducible result.
- **Names** come from the terms most *distinctive* for each cluster (lift over the whole corpus), at most three words, unique. The spec's optional one-time LLM label call is not used (no key). Roughly a quarter of the names are weak
  (for example "tired questions ask"): the clusters are real but the labels are a deterministic baseline.
- **Trend** = OLS slope of monthly mentions over 12 months normalised by the mean, plus the Mann-Kendall test; saturated needs a large niche, flat/falling launches and at least 3 funded incumbents. Thresholds in `config.py`, unit-tested on synthetic series.
- **Gaps** are grouped by the recurring *topic word* of complaint sentences (trigger words such as "slow" or "missing" are excluded so a gap names what is slow or missing). Feature-matrix holes (`missing_feature`) are not mined yet.

## Known limits
- Every niche is `flat` and several show negative growth: the snapshot samples the best-scored Show HN posts per month plus GitHub repos by creation date, so old months are over-represented. That is a property of the data
  collection, not a finding about the market; a live ingestion over time will change it.
- Gap descriptions inherit the noise of the keyword-based `problem` extraction done at ingestion.
- M9 does not consume `/features` yet (its trend feature still comes from the dates of retrieved cards).

## Verify
```
pytest services/analyst/tests -q --import-mode=importlib     # 25 tests, no cluster needed
# cluster: POST /recompute, wait for /ready, then query /niches and /gaps; SELECT count(*) FROM niches; (45 + misc)
```
