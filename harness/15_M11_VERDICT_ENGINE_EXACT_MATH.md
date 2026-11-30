OWNER: Ibrahim
STATUS: FROZEN
MODULE: M11 Verdict Engine -- `services/verdict/` (port 8024, DNS `verdict`)
SOURCES: Description 5.1-5.4 + Figure 4; Guide 2.3, 10, 12

# M11 -- Verdict Engine (exact math)

## 0. Non-negotiables
1. **Plain deterministic Python. ZERO LLM calls.** `services/verdict/**` imports no model client, no `httpx`/`requests`/`openai`/`anthropic`/`transformers`/`random`/`time`/`datetime.now`/`uuid`. Allowed imports: `decimal`, `fractions`, `json`, `dataclasses`, `typing`, `enum`, `pathlib`, `yaml`, `fastapi`, `pydantic`, `logging`, `schemas.models`. Tier-3 proves this with an AST scan.
2. Same input -> **byte-identical** output: canonical JSON (`sort_keys=True, separators=(",",":"), ensure_ascii=False`), no timestamps, no floats computed with binary arithmetic on the decision path (see 1).
3. Rules load from the Kubernetes ConfigMap `verdict-config`, mounted at `/config/{weights,thresholds,rubric_versions}.yaml` (rendered from `config/*.yaml` by `scripts/render_configmaps.sh`). Not hot-reloaded: a new ConfigMap needs a rollout. A request cannot override thresholds (except `X-Test-Config` header, accepted only when env `M11_ALLOW_TEST_CONFIG=1`, never set in k8s).
4. **`BORDERLINE` is a STABILITY value, never a verdict value.** `verdict in {GO, PIVOT, NO-GO, INSUFFICIENT_EVIDENCE}`; `stability in {STABLE, BORDERLINE}`. Any code, schema, test fixture or UI string emitting `"verdict": "BORDERLINE"` is a defect (Tier-2 and Tier-3 grep for it).
5. A model never decides or adjusts the verdict (Guide 12). M11 is the only writer of `verdict`, `stability`, `score`, `confidence`, `sensitivity`, `what_would_make_go`.

## 1. Number representation (the byte-identical rule)
* Parse every incoming number with `Decimal(str(x))` (JSON numbers are parsed with `parse_float=Decimal`). Context: `prec=28`, `ROUND_HALF_UP`.
* All decisions compare **unrounded** Decimals (`score >= T_go`, `s < floor`).
* Output rounding only at serialisation: `score` -> 2 dp, `confidence` -> 4 dp, weights -> 4 dp, `new_score` -> 2 dp, sensitivity run scores -> 2 dp. Output as JSON numbers.
* Dimension order is fixed everywhere: `demand_pain, competition, differentiation, feasibility, risk, learning`.

## 2. Inputs (POST /verdict)
`idea_id, version, run_id, profile (StudentProfile), scores[6] (DimensionScore), gate_inputs{n_sources, n_platforms, estimated_effort_hours, risk_blockers[], duplicate_products[{name, card_id}]}, objections[{dimension, claim_id, accepted}]`. Full schema: `harness/04`. `weights` are chosen from `profile.goal` via `weights.yaml` preset (the request may NOT send weights; the used weights are echoed in the verdict).

## 3. Algorithm (exact order -- Figure 4)
```
S0  validate: six distinct dimensions; every non-abstained score has >=1 evidence id (else 422 EVIDENCE_REQUIRED).
S1  challenge penalty (before gates, on scores that exist):
      for each dimension d: accepted_d = number of objections with accepted==true and dimension==d (unsupported ones are ignored)
      score_d  = clamp(score_d - min(1.0, 0.5 * accepted_d), 0, 5)
      conf_d   = clamp(conf_d  - 0.1 * accepted_d, 0, 1)          # -0.1 EACH, not capped at 2
S2  GATES, in THIS order, first failure decides and the rest are reported "skipped":
      G1 evidence   : n_sources >= 3 AND n_platforms >= 2 AND no abstained dimension
                      fail -> INSUFFICIENT_EVIDENCE; gate_detail.evidence = what was missing, verbatim numbers
                      ("need >=3 independent sources on >=2 platforms; found 2 sources on 1 platform; abstained: risk").  NEVER guesses.
      G2 feasibility: estimated_effort_hours <= hours_per_week * weeks_available * team_size
                      fail -> NO-GO; gate_detail.feasibility = "needs 240.0 h, student has 120.0 h (hours gap 120.0 h)"
      G3 risk       : risk_blockers == []      fail -> NO-GO; gate_detail.risk = blocker names, ';'-joined
      G4 duplicate  : duplicate_products == [] OR differentiation_score >= 3   (INCLUSIVE: 3.0 passes)
                      fail -> NO-GO; gate_detail.duplicate = product names
    A gate-decided verdict has score=null, confidence=null, stability=STABLE, sensitivity={runs:0, flipped:0},
    weakest_dimension=null, what_would_make_go=[] (with gate_detail explaining; feasibility shows the hours gap as the actionable number).
S3  weighted score  = sum(weight_d * score_d) / 5         # weights sum to 100, scores 0-5 -> 0..100.  DIVIDE BY 5, NEVER BY 100.
S4  confidence      = 0.7 * mean(conf_d over the six) + 0.3 * min(1, n_sources / 5)
      if confidence < 0.5 -> INSUFFICIENT_EVIDENCE (SECOND independent path; evaluated AFTER S3, BEFORE the T_go comparison).
      Output keeps `score` (computed) and `confidence`; sensitivity={runs:0}. Strictly "<": exactly 0.5 passes.
S5  decision (after gates + confidence):
      breach   = any(score_d < floor for d in FIRST FIVE dims)    # demand_pain, competition, differentiation, feasibility, risk. `learning` EXEMPT.
      if score >= T_go and not breach : GO
      elif score >= T_no              : PIVOT     # covers T_no <= score < T_go  AND  score >= T_go with a floor breach  (Figure 4 falls through)
      else                            : NO-GO
    A high score WITH a floor breach is PIVOT.  PIVOT always names weakest_dimension.
S6  weakest_dimension: if breach -> lowest-scoring breaching dimension; else lowest of all six. Ties -> canonical order.
S7  sensitivity (always exactly 14 runs on the scored path S5, never fewer):
      6 weights x {+20%, -20%}  = 12 runs      w' = w*(1+-0.2); every OTHER weight is multiplied by (100 - w')/(100 - w)   <- PROPORTIONAL, never equal shares
      least-confident dimension score x {+1, -1} = 2 runs   (clamped to [0,5]; ties on confidence -> first in canonical order)
      each run re-evaluates S3 + S5 (and G4, because the least-confident score may be `differentiation`); confidence is unchanged.
      flipped = number of runs whose verdict != base verdict.  flipped > 0  -> stability = BORDERLINE else STABLE.
      sensitivity.flips lists each flipping run: {kind, dimension, change, verdict, score}  (the card shows "what flips it").
S8  what_would_make_go (only if verdict != GO or stability == BORDERLINE):
      candidate = raise ONE dimension by whole points (+1, +2, ... capped at 5.0); full engine re-run (S3-S7) for each.
      keep candidates with new_verdict == GO and stability == STABLE; order by (points raised asc, current dimension score asc, canonical order); return at most 3.
      {change: "Raise competition from 2.0 to 3.0", new_score: 73.5, new_verdict: "GO"}
      If none exists: [] and gate_detail.what_would_make_go = "no single-dimension change reaches a stable GO".
      The textual real-world action ("narrow to a less crowded segment") is added by M9/M8 from the weakest dimension rubric; M11 only returns the number.
      Applying a change (POST /whatif {apply:{dimension,new_score}}) is a re-run in M3: scorers + engine -> NEW idea version. M11 itself never mutates state.
```
`versions` = `{engine: "m11@v1", rubrics: <rubric_set from rubric_versions.yaml>, profile_weights: <version from weights.yaml>}`.

## 4. Golden tests (MANDATORY, tolerance 0.05, three asserted tests -- `services/verdict/tests/test_golden_description_5_4.py`)
Input: goal `portfolio`, weights `{15,15,15,25,10,20}`, scores `{demand_pain 3.5, competition 2.0, differentiation 3.0, feasibility 4.0, risk 3.5, learning 4.5}`, all gates pass, `n_sources >= 5`, all confidences 0.7.
| Test | Computation | Expected |
|---|---|---|
| (a) base | 52.5+30+45+100+35+90 = 352.5; /5 | **70.5**; >= T_go 70, no breach -> `GO` |
| (b) feasibility weight 25 -> 20 | other five share the 5 freed points **in proportion** (total 75, factor 80/75): `16.0, 16.0, 16.0, 10.667, 21.333`; (56+32+48+80+37.333+96)/5 = 349.333/5 | **69.87** (about 69.9) < 70 -> that run is `PIVOT` -> final card **`verdict: GO`, `stability: BORDERLINE`** |
| (c) competition 2.0 -> 3.0 | base weights: 367.5/5; same (b) perturbation: 365.333/5 | **73.5** and **73.07** (about 73.1) -> **stable GO** (`flipped == 0`) |
Reference run of the base card (verified in design): `sensitivity.runs == 14`, `flipped == 4` (competition +20%: 69.42; feasibility -20%: 69.87; learning -20%: 69.53; demand_pain score -1: 67.50), `stability == BORDERLINE`, `weakest_dimension == "competition"`. With competition = 3.0: `flipped == 0`, `STABLE`.

## 5. Unit-test inventory (every gate, threshold edge, sensitivity run, what-if)
* Each gate: pass, fail, boundary (`n_sources==3 & n_platforms==2` passes; `effort == available` passes; `differentiation == 3.0` passes the duplicate gate, `2.99` fails), and **gate order** (a fixture failing G2 and G4 reports G2 only; failing G1 and G2 reports G1 only).
* Thresholds: `score == 70.0` -> GO; `69.99` -> PIVOT; `50.0` -> PIVOT; `49.99` -> NO-GO; floor: `1.5` passes, `1.49` breaches; **learning = 0.0 with all else fine does NOT breach**; **score 80 with competition 1.0 -> PIVOT naming competition**.
* Confidence: formula to 4 dp (0.7*0.7+0.3*1 = 0.79; mean 0.6 & 2 sources: 0.42+0.12 = 0.54); `0.4999` -> INSUFFICIENT; exactly `0.5` passes; confidence path is hit even when every gate passes and score >= 70.
* Challenge: 1 accepted objection -0.5/-0.1; 2 -> -1.0/-0.2; 3 -> -1.0 (cap) / -0.3; unsupported ignored; clamp at 0 and at confidence 0.
* Sensitivity: exactly 14 runs always on the scored path; proportional redistribution vector for a SECOND profile -- `startup` `{25,20,20,15,15,5}`, demand_pain -20% -> `{20, 21.3333, 21.3333, 16.0, 16.0, 5.3333}` and **not** the equal-share vector `{20,21,21,16,16,6}`; weights always re-sum to 100 (+-1e-9); +20% on a weight; score clamp at 5 and 0; tie-break for least-confident.
* What-if: returns `{change,new_score,new_verdict}`; the example (competition 2->3) yields 73.5 / GO / STABLE; applying through M3 creates version+1.
* Determinism: 10 identical requests -> 10 identical byte strings; `PYTHONHASHSEED` varied -> identical.
* Schema: `verdict` enum rejects `"BORDERLINE"`; response validates against `schemas/json/Verdict.schema.json`.
* No-LLM audit and negative test for Guide mistake #3: `tests/test_no_llm_imports.py`.

## 6. Interfaces
`POST /verdict`, `POST /whatif`, `GET /health` (process alive), `GET /ready` (config files loaded and validated: presets sum to 100, thresholds sane). Errors: `harness/04` envelope; 422 `EVIDENCE_REQUIRED`, `WEIGHTS_INVALID`, `DIMENSIONS_INCOMPLETE`.

## 7. Done when
All of section 5 passes in CI job `verdict-tests`; the golden table reproduces to 0.05; `/ready` fails if ConfigMap invalid; image `verdict:<sha>` builds non-root; Tier-2 section A and Tier-3 sections A-B are green.
