# M11 Verdict Engine: handover (Ibrahim)

**Service:** `services/verdict` (port 8024, `http://verdict:8024`). **Spec:** `harness/15`. **Zero LLM calls**: plain Python, `Decimal`, byte-identical output.

## What it guarantees
- Decimal arithmetic end to end; decisions compare **unrounded** values; outputs are rounded only when serialised (score 2 dp, confidence 4 dp).
- Same request -> same bytes (canonical JSON: sorted keys, no whitespace, no timestamps). Tested across `PYTHONHASHSEED` values.
- `verdict` is one of `GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE`. **`BORDERLINE` is a `stability` value, never a verdict.**
- Gates run in order evidence -> feasibility -> risk -> duplicate; the first failure decides and the rest are reported `skipped`.
- Score = `sum(weight * score) / 5` (weights sum to 100). Confidence = `0.7 * mean(conf) + 0.3 * min(1, n_sources / 5)`; below 0.5 -> `INSUFFICIENT_EVIDENCE`.
- Floor (1.5) applies to the **first five** dimensions only; `learning` is exempt. A high score with a floor breach is `PIVOT` and names the weakest dimension.
- Exactly **14** sensitivity runs on the scored path; the displaced weight is redistributed **in proportion**.

## How the orchestrator (Stream B, B-4) calls it
`POST /verdict` with the full request below. **The request may not contain `weights`** (HTTP 422 `WEIGHTS_INVALID`); they come from `profile.goal` and the ConfigMap.

```json
{
  "idea_id": "idea_1", "version": 1, "run_id": "run_1",
  "profile": {"user_id": "u1", "hours_per_week": 10, "weeks_available": 12, "team_size": 1, "compute": "laptop", "goal": "portfolio"},
  "scores": [
    {"dimension": "demand_pain", "score": 3.5, "confidence": 0.7, "evidence_ids": ["card_8f21#c2"], "features": {},
     "reason": "...", "rubric_version": "demand_pain@v1", "model": "hosted@x", "abstained": false}
  ],
  "gate_inputs": {"n_sources": 5, "n_platforms": 2, "estimated_effort_hours": 80, "risk_blockers": [], "duplicate_products": []},
  "objections": [{"dimension": "competition", "claim_id": "c1", "accepted": true}]
}
```
All six dimensions are required exactly once. A non-abstained score must cite at least one evidence id (422 `EVIDENCE_REQUIRED`); a scorer that cannot
cite evidence must send `"abstained": true, "score": null`, which makes gate G1 return `INSUFFICIENT_EVIDENCE` and names the dimension.

`POST /whatif` takes the same body plus `"apply": {"dimension": "competition", "new_score": 3.0}` and returns the verdict for that scenario. It is pure:
it never mutates state. Applying a change for real is a re-run in M3 that creates a new idea version.

Errors use the `ErrorEnvelope` (`{"error": {"code", "message", "request_id", "details"}}`): `EVIDENCE_REQUIRED`, `WEIGHTS_INVALID`,
`DIMENSIONS_INCOMPLETE`, `WHATIF_INVALID`, `VALIDATION_ERROR`, `CONFIG_INVALID` (503).

## The thin-slice bridge (REMOVE when B-4 lands)
`src/thin_slice_compat.py` accepts the bootstrap orchestrator stub's old body `{"goal": ..., "scores": {dimension: number}}` and expands it with visible
placeholder values (`model: stub@thin-slice`, evidence `card_0001#c1`) so `make thin-slice` stays green. A real request (scores as a **list**) never takes
that path. Once the real orchestrator sends the full contract, delete that module, its import and the two tests marked "thin-slice bridge".

## Configuration (not hot-reloaded)
`/config/{weights,thresholds,rubric_versions}.yaml` from the `verdict-config` ConfigMap, rendered by `scripts/render_configmaps.sh`. `/ready` returns 503
`CONFIG_INVALID` when a preset does not sum to 100, thresholds are insane, or a file is missing. A new ConfigMap needs a rollout.

## Verify
```
pytest services/verdict -q --import-mode=importlib         # 77 tests incl. the Description 5.4 golden cases
python eval/audits/ast_no_llm.py services/verdict          # AST proof: no model client, network or nondeterminism
make thin-slice                                            # GO 70.5 through the real engine on the cluster
```
Golden numbers (tolerance 0.05): base 70.5 GO; feasibility weight 25 -> 20 gives 69.87 (a PIVOT run, so the card is `GO` + `BORDERLINE`); competition 2 -> 3
gives 73.5 and 73.07 (stable GO). Reference run: `flipped == 4` (competition +20%: 69.42, feasibility -20%: 69.87, learning -20%: 69.53, demand_pain score -1: 67.50).

## Not done yet
Measured requests/limits (A1.9), final tuned thresholds (A-15), a decision record for the sensitivity method (joint PR).
