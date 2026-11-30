OWNER: Ibrahim
STATUS: FROZEN
MODULE: M7 Niche and Trend Analyst -- `services/analyst/` (8021, DNS `analyst`)
SOURCES: Description M7, 3.1 step 2, 3.2 step 4; Guide Figure 1 (niches, niche_stats)

# M7 -- Niche and trend analyst

## Must have (verbatim)
Named niches, monthly time series, a list of gaps that feeds M8 and M9.

## Method
* **Clustering -> named niches:** cluster card embeddings (chunk `#c0` vectors) with HDBSCAN (min_cluster_size 15) on UMAP-reduced (n=15) vectors; merge clusters with centroid cosine > 0.85; each niche gets a **name** from the top TF-IDF terms of member cards, refined by a one-time LLM label call constrained to <= 3 words and checked to be unique (names are stored, not regenerated per request -> stable). Cards' `niche` column and `niches(id,name,size)` are written; `niche_tags` on cards come from nearest 2 niches. Outliers go to niche `misc` (excluded from trends).
* **Monthly time series** (`niche_stats(niche_id, month, launches, mentions)`): `launches` = cards with `published_at` in month and `stage in (launched, seed, ...)`; `mentions` = card_sources rows with that month's `fetched_at/published_at`. 24-month window; months with no data are explicit zeros.
* **Trend classification** (`niches.trend_slope`, `status`): OLS slope of `mentions` over the last 12 months normalised by the mean; Mann-Kendall test for significance. `rising`: slope > +0.05/month and p < 0.1; `saturated`: size above the 75th percentile AND `launches` per month flat/declining AND >= 3 funded (funding_usd > 0) incumbents; else `flat`. Thresholds in `services/analyst/src/config.py`, unit-tested on synthetic series.
* **Gap list (feeds M8 and M9):** for each niche, `gaps = [{gap_id, niche, description, kind: "complaint|missing_feature|underserved_user", evidence_ids, support: n_cards}]` mined from (a) complaint-bearing chunks (negative-sentiment + patterns "wish", "missing", "too slow", "no way to") clustered per niche, (b) feature-matrix holes: features mentioned in complaints that no competitor card lists. **Every gap carries evidence ids**; gaps with support < 3 are dropped. M8 must cite `gap_id`s; M9 competition/differentiation scorers read the gap list as a computed feature.
* Computed features exposed to M9: `n_competitors_in_niche`, `saturation`, `trend_growth` (6-month mention growth), `funding_median_usd`.

## Interfaces
`GET /niches?status=rising|flat|saturated`, `GET /niches/{id}` (series + top cards), `GET /gaps?niche=<id>&limit=`, `GET /features?idea_id=` , `POST /recompute` (called after ingestion; idempotent, deterministic seed), `/health`, `/ready` (KB reachable, niches table non-empty or flagged empty).

## Tests
series correctness from a fixture KB, classification on synthetic rising/flat/saturated series, gap extraction determinism (fixed seed -> same ids), every gap has >= 3 supporting evidence ids that exist in the KB, niche names unique and stable across recompute, `misc` excluded from trend.

## Done when
>= 12 named niches with series and status in the DB after M6i; `/gaps` returns evidence-backed gaps consumed by M8's Discover run on the cluster.
