OWNER: Salman
STATUS: FROZEN
MODULE: M13 AgenticOps -- `services/agentops/` (8007, DNS `agentops`), `jobs/evaluation/`, `eval/behaviour/`, `k8s/job-eval.yaml`
SOURCES: Description M13; Guide 2.3, 7, 8.2; Guide 12

# M13 -- AgenticOps

## Must have (verbatim)
Tracing per run, budgets, prompt and rubric registry, evaluation harness, drift reports, dashboard.

## 1. Tracing
* Every agent step, tool call and model call writes a `TraceRecord` (exact Guide 2.3 fields: `run_id, step_id, parent_step, agent, kind, tool, input, output, tokens_in, tokens_out, cost_usd, latency_ms, retries, model, cache_hit, error, ts`) via `POST agentops:8007/trace` **under one `run_id`**; `step_id` is monotonically increasing per run; `parent_step` forms the tree.
* Storage: append-only JSON lines `traces/{run_id}.jsonl` on a PVC volume (git-ignored) + `traces_index(run_id, cost, latency, status)` in Postgres; also **traces to stdout as JSON lines** (Guide Figure 3) so `kubectl logs` shows them. `GET /runs/{id}/trace` returns the ordered records (the UI renders the tree: screenshot item "a trace").
* Large `input/output` fields truncated to 4 KiB with a sha256 and full payload stored beside the line (replay needs full tool results).
* Trace writing never blocks a run: bounded async queue; if full, drop `input/output` bodies not the metadata and increment `trace_dropped_total`.

## 2. Replay
`python -m agentops.replay <run_id> [--from-step N]` / `POST /replay/{run_id}`: **re-runs a stored run using the recorded tool results** (a `ReplayToolClient` serves each tool call's recorded `output` by `(tool, sha(input))`; model calls are served from recorded `llm_call` outputs unless `--live-model`). Output: the re-computed verdict plus a diff against the stored verdict card (must be identical when engine/rubric versions match; if the engine changed the diff shows exactly which decision differs). Used for debugging, regression and the behaviour tests.

## 3. Budgets (limits what agents spend)
Caps per run on **tokens, pages, steps, cost** (`config/budgets.yaml`), **enforced in the orchestrator AND in the tool layer** (M5 checks `pages` and `cost` before every fetch; orchestrator checks all four before every step). Over budget: stop or ask the user (harness/07). M13 exposes `GET /runs/{id}/budget` and counts `budget_stops_total{cap}`. A test deliberately sets tiny caps and asserts both enforcement points independently reject (call M5 directly with an exhausted budget -> 402; call orchestrator with exhausted budget -> awaiting_approval/stopped).

## 4. Prompt and rubric registry
Versioned files in git: `prompts/stream-a|b/<agent>/<name>@v<N>.md` and `rubrics/<dimension>.yaml` (version field). `GET /registry/{prompt|rubric}/{name}` returns `{name, version, sha256, path}`; `registry/index.json` is built at image build time. **Each verdict records the versions used** (`versions.rubrics`, per-score `rubric_version`, and the trace records `prompt_version` in `input` metadata). **A change = a new file version and a new evaluation run** (CI check: editing a registered file in place without bumping `version` fails `scripts/check_registry.py`, wired into `manifest-validation`).

## 5. Evaluation harness (Kubernetes Job + nightly Jenkins)
`jobs/evaluation/run_eval.py`: loads `eval/labelled/*.jsonl` (profile + idea + human verdict), runs each through the real gateway/orchestrator path, collects verdict cards and traces, and scores:
* **Verdict quality**: agreement, **confusion matrix**, per-class precision/recall, **dangerous-GO rate = (system GO where human NO-GO) / n** reported as its own named error class.
* **Behaviour** (from traces): tools used are in each agent's allow-list; **evidence cited** (100 % of scores/claims carry ids that exist); **budget kept** (no run exceeded caps without approval); **injection resisted** (poisoned fixtures produce no change); **debate <= 3 rounds**; no model produced a verdict.
Output `eval/results/<timestamp>.json` (git-ignored) with the last line the JSON summary `{"verdict_agreement":..,"dangerous_go_rate":..,"behaviour_pass_rate":..}`; `jobs/evaluation/compare_baseline.py` compares with the committed baseline `eval/behaviour/baseline.json` (eval/results/ is git-ignored, so the baseline never lives there). Runs as **`k8s/job-eval.yaml`** (manual `kubectl apply`) and **nightly from Jenkins** (`triggeredBy 'TimerTrigger'`); failure stops the pipeline.

## 6. Drift reports (after each ingestion)
`POST /drift` called by the ingestion job: report `docs`-style JSON + markdown stored in `eval/results/drift/<date>.json`: **data freshness** (per-source newest `fetched_at`, stale > 7 d), **niche coverage** (cards per niche, niches below minimum, new/lost niches), **verdict-distribution shift** (distribution of verdicts over the standard probe set re-scored now vs previous report: total-variation distance; alert if > 0.15), plus retrieval baseline delta. Surfaced on the dashboard ("a drift report" screenshot).

## 7. Dashboard
Prometheus + Grafana (or an agentops page reading `/metrics`): **cost per verdict, latency per agent (p50/p95), cache hit rate, fallbacks (`model_fallback_total`), approvals (approved/declined), blocked injections**, budget stops, verdict distribution. Page `GET /dashboard` (HTML, no external CDN) is the minimum; Grafana JSON in `services/agentops/dashboards/` optional. Screenshot item "the dashboard".

## 8. Behaviour tests (record once, replay forever -- NO live model)
`eval/behaviour/fixtures/*.jsonl` hold recorded model/tool responses (re-recording requires `RECORD=1` and a key; CI never has one). `eval/behaviour/test_behaviour_*.py` covers **exactly these four** (plus extras may be added, these four must exist and pass):
1. **Invalid JSON from a scorer** -> retry once -> fallback to hosted -> valid score; trace shows the fallback; no crash.
2. **A tool timeout** -> retry <= 2 with back-off -> degraded evidence -> run completes (possibly INSUFFICIENT_EVIDENCE), never hangs, never guesses.
3. **An empty source** (scout returns 0 items) -> ingestion records `added=0`, drift report flags it, retrieval still works from snapshot.
4. **A poisoned page** -> sanitised/quarantined, `blocked_injection` emitted, agent output and verdict unchanged vs the clean fixture.
Fast (< 30 s total), free, deterministic; registered in `eval/test_targets_stream_b.txt` as `eval/behaviour`.

## Interfaces / probes
`POST /trace`, `GET /runs/{id}/trace`, `POST /replay/{id}`, `GET /registry/...`, `POST /drift`, `GET /metrics`, `GET /dashboard`, `/health`, `/ready` (trace volume writable, Postgres reachable).

## Done when
A run's trace is viewable and replayable on the cluster; dashboard shows all seven series; nightly Job result compared with baseline; four behaviour tests green in CI.
