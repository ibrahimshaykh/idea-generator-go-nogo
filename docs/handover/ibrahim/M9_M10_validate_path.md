# M9 validation agents and M10 scorer: handover (Ibrahim)

**Services:** `services/validators` (8022) and `services/scorer` (8023). **Specs:** `harness/13`, `harness/14`. Both are deployed and Ready on the cluster.

## The Validate path (what the orchestrator, Stream B B-4, calls)
```
POST validators:8022/validate-idea {idea, profile, evidence?, run_id}
   -> {scores:[6 DimensionScore], gate_inputs{n_sources,n_platforms,estimated_effort_hours,risk_blockers[],duplicate_products[]}, features}
POST verdict:8024/verdict {idea_id, version, run_id, profile, scores, gate_inputs, objections}      # see M11_verdict.md
```
`idea` = `{title, text, core_features[], customer, niche, named_competitors[]}`. `POST /score-one {dimension, ...}` re-runs a single dimension (the what-if path).
Neither service ever produces a verdict.

**Verified on the cluster** with `services/validators/integration/e2e_validate.py`: an "offline-first habit tracker" idea scored demand 4 (34 independent sources on 3 platforms),
competition 3, differentiation 5, feasibility 5, risk 4, learning 4, every score citing real `card_x#cN` ids, and M11 returned **GO 85.0, STABLE, confidence 0.8378**, 14 sensitivity runs, 0 flips,
weakest dimension competition. With the KB empty or down every dimension abstains and M11 returns `INSUFFICIENT_EVIDENCE` (tested).

## M9: four scorers, features in code
S1 demand -> `demand_pain`; S2 -> `competition`, `differentiation`; S3 -> `feasibility`, `learning` (both need the profile); S4 -> `risk`. They run in parallel, each with a 30 s timeout;
a failing scorer abstains only its own dimensions. Per scorer: retrieve evidence (demand uses one filtered search per platform so platform independence is observable), compute features
(`features/compute.py`, `effort.py`), call M10, **post-validate** (schema, every evidence id was actually retrieved, score does not contradict its features), retry once, then abstain.
Named competitors that are not KB cards are stripped from the reason and cost 0.2 confidence. Effort is bottom-up from a per-feature hours table plus a 20 % integration margin.

## M10: backends
`SCORER_BACKEND=rules` (default, deployed): deterministic rubric anchors from the features; abstains when a feature or evidence is missing; also the transparent baseline for the
base/fine-tuned/hosted comparison. `SCORER_BACKEND=model`: local fine-tuned model (GGUF from `MODEL_PATH`) -> **retry once with a stricter prompt** -> hosted model (`HOSTED_MODEL_NAME` +
`HOSTED_API_KEY` from a Secret) -> abstain; every fallback is logged (`kind: llm_call, error: fallback:<why>`) and counted (`model_fallback_total`). Output validation is strict: JSON only, no code
fences, no extra keys (a `verdict` key is rejected), evidence ids must be among those supplied. `/ready` is 503 in model mode until a model can answer.

## Known limitations (be honest in the report)
- The rules baseline is crude by design. In the verified run it gave differentiation 5 for a crowded niche, because its gap measure only checks whether the idea's stated features
  appear in competitor cards. This is exactly the gap a fine-tuned or hosted model should close, and it is what the comparison table (A-14) will show.
- **No fine-tuned model exists yet and no hosted key is configured** (training needs a GPU session; the key must come from you as a Secret, never in git). The model path is fully tested with fake
  backends, not with a real model.
- `trend_growth` is estimated from publication dates of retrieved cards until M7 provides niche statistics.

## Temporary bridges (remove when B-4 lands)
`services/verdict/src/thin_slice_compat.py` and `services/scorer/src/legacy_bridge.py` accept the bootstrap orchestrator stub's old request bodies so `make thin-slice` stays green. Real requests never use them.

## Verify
```
pytest services/scorer services/validators -q --import-mode=importlib     # 83 + 59 tests, no network
# cluster: port-forward validators and verdict, then
VALIDATORS_URL=... VERDICT_URL=... python services/validators/integration/e2e_validate.py
```
