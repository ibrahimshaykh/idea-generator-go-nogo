OWNER: JOINT
STATUS: FROZEN
RUN BY: **Ibrahim's agent against Salman's modules** for sections E-F; sections A-D audit Ibrahim's own deliverables and are cross-checked by Salman's Tier-1 agent.
SCOPE: math audit, data volume, retrieval, fine-tuning data, rubrics.

# Evaluator Tier 2 -- Intermediate

## A. M11 math audit (`pytest services/verdict -q`; each item is a named test)
| Id | Assertion | Expected |
|---|---|---|
| A1 | Golden (a): portfolio base | `score == 70.5 +- 0.05`, verdict `GO` |
| A2 | Golden (b): feasibility weight 25->20, proportional share | weights `16, 16, 16, 10.667, 21.333` (+-0.001), score `69.87 +- 0.05`, that run `PIVOT`, card `verdict GO` + `stability BORDERLINE` |
| A3 | Golden (c): competition 2.0->3.0 | `73.5 +- 0.05` base, `73.07 +- 0.05` perturbed, `stability STABLE`, `flipped == 0` |
| A4 | `sensitivity.runs == 14` on every scored verdict (GO, PIVOT, NO-GO); `0` only when decided by gate/confidence | exact |
| A5 | **Proportional vs equal** on a SECOND profile (`startup`, demand_pain -20%) | `{20, 21.3333, 21.3333, 16, 16, 5.3333}` and **not** `{20,21,21,16,16,6}` |
| A6 | `learning` exempt from floor | learning 0.0 + others fine + score >= 70 -> `GO` |
| A7 | High score + floor breach | score 80, competition 1.0 -> `PIVOT`, `weakest_dimension == "competition"` |
| A8 | `verdict` never `BORDERLINE` | enum rejects; grep of repo for `"verdict": "BORDERLINE"` / `verdict == "BORDERLINE"` -> 0 hits |
| A9 | Confidence to 4 dp | `0.7*mean + 0.3*min(1,n/5)` examples: (0.7, n=5) -> `0.7900`; (0.6, n=2) -> `0.5400`; `0.4999` -> INSUFFICIENT, `0.5000` passes; INSUFFICIENT even when score >= 70 |
| A10 | Challenge cap | 3 accepted objections -> score -1.0 (not -1.5), confidence -0.3; unsupported ignored; clamps [0,5]/[0,1] |
| A11 | Gate order and numbers | evidence -> feasibility -> risk -> duplicate; hours gap numeric; duplicate passes at differentiation == 3.0 (inclusive), fails at 2.99; failing G1 and G2 reports G1 only |
| A12 | Divide by 5 | mutation test: replacing `/5` by `/100` makes A1 fail |
| A13 | What-if | returns `{change,new_score,new_verdict}`; example yields competition 2->3 = 73.5 GO |

## B. Knowledge base volume (`python -m jobs.ingestion.audit` against the cluster DB or snapshot)
`cards >= 1500`; `len(per_source) >= 3`; `platforms >= 2`; `duplicate_url_keys == 0`; `cards_without_url == 0`; re-running ingestion adds `0` cards; `data/snapshot/MANIFEST.json` count == snapshot lines; `--source snapshot` rebuild works offline.

## C. Retrieval
`wc -l eval/retrieval/queries.jsonl >= 20`; `eval/retrieval/baseline.json` exists; `pytest eval/retrieval` **passes without skipping** (`-rs` shows no skip) and fails if baseline is raised above achieved (mutation check); every result id matches `^card_[0-9a-f]+#c\d+$`; hybrid recall@5 >= vector-only recall@5 in `ablation.json`.

## D. Fine-tuning data and rubrics
* `jobs/finetune/data/{train,test}.jsonl`: `wc -l` train+test **>= 300**; **>= 60 records `checked: true`** and all inside the evaluation set; each line parses, has exactly roles `system,user,assistant`, assistant content is valid JSON with `score,confidence,evidence_ids,reason`; all six dimensions present and score levels 0-5 covered (report lists gaps); `jobs/finetune/RUNS.md` lists rank, lr, epochs, batch size.
* **Six complete rubric files** in `rubrics/`: `demand_pain, competition, differentiation, feasibility, risk, learning`, each with `dimension, version, scale: 0-5`, **anchors for 0,1,2,3,4,5**, `features`, `output_schema`, **>= 1 worked example per level**; `config/rubric_versions.yaml` lists the same versions.
* `config/weights.yaml` rows sum to 100 for all three goals.

## E. Scorer / M9 (against Salman's callers and Ibrahim's own)
Scorer server answers `/score` with schema-valid JSON for each dimension; invalid-output retry once then hosted fallback is logged; M9's four scorers run in parallel (timing test); a scorer given no evidence **abstains**.

## F. Salman's modules, intermediate (run by Ibrahim's agent)
M2 key test (profile_version and rubric_set in key; negative test); M5 allow-list/robots/sanitiser unit tests; M3 state-machine table tests; debate cap 3; gateway validation/rate-limit tests; UI component tests run (`npm test -- --run`); `pytest eval/behaviour` green.
PASS = every row passes. Any failure goes back to the owner with the failing test id.
