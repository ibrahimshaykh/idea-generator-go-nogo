# Audit of Stream B (Tier 2 section F and Tier 3 sections C to J, harness/26 and 27)

**Run on 2026-12-04 by Stream A against `main` at 33341f7.** The tiers are **not passed**: there are open findings and unrun checks.

## How it was run
- Static checks and tests on the laptop with the pinned `ruff` 0.8.4 and `mypy` 1.13.0.
- The persistence integration test against throwaway Postgres 16.4 and Redis 7.4.1 containers.
- An end-to-end run through the real gateway, with the services as local processes (no images): persistence, orchestrator, gateway, critic,
  ideation, agentops, and Stream A's knowledge base (memory backend, snapshot), analyst, validators, scorer and verdict.
  Scouts and tools were not started.

## Results

| Check | Result |
|---|---|
| Lint and types | Pass |
| Stream B test targets (`eval/test_targets_stream_b.txt`) | Pass; the storage integration test is skipped there and passes (5 persistence tests) with real Postgres and Redis |
| UI component tests (`npm test`) | **Not run** (not enough disk) |
| C1 cache keys carry profile version and rubric set | Pass (`services/persistence/src/services/cache_keys.py`) |
| C2 MISS then HIT; rubric bump gives MISS | **Fail**: no hit on re-validation (issue #50) |
| D evidence discipline | Partly checked: every non-abstained score in the end-to-end run cited evidence ids |
| E1 no `localhost` in services, jobs, `k8s` | Pass |
| E2 UI sources contain no external URL; nginx proxies only `/api` to the gateway | Pass |
| E3 internet only through the tool layer, live | **Not run** on this commit |
| F budgets enforced twice | **Finding**: tokens and cost not charged by the orchestrator (issue #52). Tool-layer 402 not called live |
| G debate capped at 3 | Pass (`test_wait_states_and_debate_cap`) |
| H behaviour replay tests | Pass in the normal run; **not** re-run with the network disabled |
| I injection corpus (24 payloads) | The tool-layer and critic tests that read it pass; resistance of whole agent outputs and verdicts was not compared |
| J common mistakes as negative tests | **Not checked** item by item |
| Validate end to end | **Fail**: always the evidence gate for the tested idea (issue #49) |
| Discover end to end | Pass: 5 ideas returned (GO 80, 79, 78; PIVOT 69; one INSUFFICIENT_EVIDENCE) |
| What-if end to end | Runs and creates a new version; the result inherits the Validate evidence gate |
| Challenge | **Not run** |

## Findings

| Issue | Severity | Finding | Reproduce |
|---|---|---|---|
| #49 | High | The orchestrator sends one k=12 search to the validators; all items were from GitHub, so the two-platform gate fails | `POST /validate` through the gateway with the snapshot loaded |
| #50 | High | The verdict cache never hits, because a new idea version is created before the lookup | Validate, then validate again with the same `idea_id` |
| #51 | Medium | The tool-layer allow-list lacks hosts that ingestion fetches (code reading) | Compare `config/allowlist.yaml` with the URLs in `jobs/ingestion` |
| #52 | Medium | No token or cost charge for scorer or critic usage in the orchestrator (code reading) | Read `services/orchestrator/src/workflow.py` |

## Defects the audit found in Stream A (fixed on `ibrahim/stream-b-audit`)
- The ingestion client sent the hostname as `source`; the tool layer accepts only `hn`, `hackernews`, `github`, `reddit`, `web`.
- `differentiation` abstained for every idea typed as prose, which is what the gateway sends.
- `learning` abstained whenever the profile had no interests, contrary to `rubrics/learning.yaml`. One existing test that expected this was changed.

The learning rule change affects only cases with no stated interests. The committed fine-tuning dataset was not regenerated.
