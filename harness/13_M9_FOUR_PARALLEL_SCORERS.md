OWNER: Ibrahim
STATUS: FROZEN
MODULE: M9 Validation agents -- `services/validators/` (8022, DNS `validators`)
SOURCES: Description M9, 3.2, 5.1; Guide 2.2, 10, 12

# M9 -- Four parallel scorers

## Must have (verbatim)
Own rubric, tools and output schema each. Computed features plus model judgment. Every score cites evidence ids, otherwise the scorer abstains.

## The four scorers and the six dimensions
| Scorer | Dimensions emitted | Rubric files | Tools | Computed features (code, from KB/M7) |
|---|---|---|---|---|
| S1 Demand and Pain | `demand_pain` | `rubrics/demand_pain.yaml` | `search_kb`, `niche_stats` | `n_sources, n_platforms, complaint_count, trend_growth` |
| S2 Competition and Differentiation | `competition`, `differentiation` | `rubrics/competition.yaml`, `rubrics/differentiation.yaml` | `search_kb`, `check_competitor`, `get_gaps` | `n_direct_competitors, competitor_funding_median, saturation, gap_coverage, feature_overlap_max` |
| S3 Feasibility for this student (also `learning`, both profile-driven) | `feasibility`, `learning` | `rubrics/feasibility.yaml`, `rubrics/learning.yaml` | `profile`, `estimate_effort`, `search_kb` | `estimated_effort_hours, available_hours, hours_margin_ratio, skill_match_ratio, compute_fit` |
| S4 Risk | `risk` | `rubrics/risk.yaml` | `search_kb`, `risk_checklist` | `risk_flags:[legal|privacy|safety|platform_dependency|regulated]`, `blockers[]` |
(Decision: the description names four scorers but six dimensions; `learning` is scored by S3 because it needs the same profile inputs. Recorded in `docs/decisions/`.)

## Each scorer = features (code) + judgment (M10) + evidence rule
1. Retrieve evidence from M6 (`/search`); compute features **in code** (deterministic functions in `services/validators/src/features/*.py`, unit-tested).
2. Build the prompt from the **versioned rubric** (`rubric_version` echoed) + features + numbered evidence blocks `[card_8f21#c2] quote`.
3. Call M10 `POST /score` (fine-tuned) -> on invalid JSON retry once -> hosted fallback (M10 owns this; M9 just records `model`).
4. **Post-validate**: schema valid; every `evidence_ids[i]` is among the retrieved ids (a fabricated id -> reject, retry once, then abstain); `score` in [0,5]; confidence in [0,1]; score vs features sanity (e.g. `n_sources == 0` cannot score >= 3 on demand).
5. **Abstain, never guess:** no usable evidence ids -> `{abstained:true, score:null, confidence:0, reason:"no evidence retrieved for ..."}`. Abstention fails the M11 evidence gate -> INSUFFICIENT_EVIDENCE.
6. The four scorers run **in parallel** (`asyncio.gather`, each with its own timeout 30 s); one scorer failing yields that dimension abstained (not a crash).
* **Gate inputs produced here** (consumed by M11): `n_sources, n_platforms` (distinct independent sources = distinct canonical domains of cited cards' `card_sources`; platforms = distinct `card_sources.platform`), `estimated_effort_hours` (S3: bottom-up from `core_features` x per-feature hours table in `services/validators/src/effort.py`, plus 20 % integration margin), `risk_blockers[]` (S4 hard blockers: scraping a ToS-forbidden site, personal health/financial advice without licence, minors' data, illegal content), `duplicate_products[]` (S2: KB cards with same `customer` and feature overlap >= 0.7).
* **Competitor-existence rule:** any competitor named in a reason or in `duplicate_products` must exist as a KB card (`POST kb /competitors/check`); otherwise the claim is stripped and the score confidence reduced by 0.2.

## Interfaces
`POST /validate-idea {idea, profile, evidence?, run_id}` -> `{scores:[6 DimensionScore], gate_inputs, features}`; `POST /score-one {dimension, ...}` for what-if (re-run only one scorer, harness/07). `/health`, `/ready` (KB + scorer reachable).

## Tests (replay, no live model)
parallel overlap timing; each scorer's schema; fabricated evidence id rejected; empty evidence -> abstain; feature functions on fixtures (e.g. effort 240 h vs available 120 h -> gap 120); invalid-JSON-from-scorer path (behaviour test #1, harness/17); competitor not in KB stripped; learning scored from profile interests/skills.

## Done when
`/validate-idea` on the thin-slice idea returns six scores with real KB evidence ids; abstention path produces INSUFFICIENT_EVIDENCE through M11 on the cluster.
