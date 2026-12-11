# Requests from Stream A to Stream B or joint owners

| # | Owner | Need | Why | Stub or workaround today |
|---|---|---|---|---|
| 1 | Salman (M5) | Real `POST /fetch` per `harness/04`, returning the response body in `text` for the JSON APIs of Hacker News, GitHub and DEV, with those hosts on the allow-list | Ingestion must reach the internet only through M5. The sanitiser must not corrupt JSON | `jobs/ingestion/fetch.py` uses M5 when `TOOLS_URL` is set. Tested against a local stand-in |
| 2 | Salman (`k8s/_shared`) | A `models` PersistentVolumeClaim and an egress rule for Job `model-import` | `k8s/job-model-import.yaml` cannot run without them | Not run |
| 3 | Salman (M3, B-4) | Call `POST /validate-idea` then `POST /verdict` with the full contract | Then the two thin-slice bridges in verdict and scorer can be deleted | Bridges in place |
| 4 | Salman (M4) | Scouts stage raw records, or post cards to `kb /ingest` | The daily CronJob never fetches by itself | The CronJob re-ingests the snapshot |
| 5 | Salman (`scripts/`) | Adopt `--staged` and `--author-from-git-config` in `check_ownership.py`, call `make hooks` from `scripts/bootstrap_dev.sh`, add `scripts/verify_hooks.sh` and the CI advisory warning | The hook set lives in `.githooks/` and works without these | `.githooks/guard.py` and `.githooks/verify_hooks.sh` |
| 6 | Salman (`docs/run_salman.md`) | Make `make hooks` the first command | The hooks are the only guard while `main` is unprotected | None |
| 7 | Salman (M14: `Jenkinsfile`, `scripts/`) | Apply `evidence/N6_jenkins_fixes.patch` with `git am` | On `main` the pipeline fails at Push (scripts are not executable), the Jenkins image cannot install current plugins and has no `python` command, and any early failure runs `rollout undo` on every deployment | Jenkins runs use a patched copy of the repository that exists only inside the local Jenkins container |

## 2026-12-10: UI redesign in Salman's path (local, not committed)

Ibrahim asked for a full visual redesign of `services/ui`. Behaviour, API calls and the 9 component tests are unchanged (all pass).
Changed: `src/App.tsx`, `src/components.tsx`, `src/styles.css`, `src/main.tsx`, `index.html`, `public/favicon.svg`,
`package.json` and `package-lock.json` (adds pinned fonts `@fontsource-variable/overpass` 5.3.1 and `@fontsource/overpass-mono` 5.3.1).
Added: `services/ui/PRODUCT.md`, `services/ui/DESIGN.md` (the design system), `services/ui/.impeccable/` (design tool files).
Salman: please review before anything is merged; nothing is pushed until Ibrahim approves.

## Run cost always showed $0.00 (2026-12-11, local, not committed)
`Workflow.charge` was only ever called with `steps`, so `cost_micro_usd` never moved and the UI "Cost" stayed at $0.00 even after an approved deep search.
Change in `services/orchestrator/src/workflow.py` (`search_deep`): when the deep search runs, the policy estimate (`deep_search_estimate_usd`, $0.21) is charged to the run budget before calling scouts. Declined searches cost nothing.
Test added: `test_approved_deep_search_is_charged_to_the_run_cost` in `services/orchestrator/tests/test_validate.py` (12/12 orchestrator tests pass). Checked in the browser: approved deep search, the run panel showed Cost $0.21.
Note: a run that finds knowledge-base evidence never does a deep search, so its cost is truly $0.00 (rules scorer, no paid model).

## Salman-owned changes are in a patch (2026-12-11)
The ownership guard does not let Ibrahim commit Salman's paths, so these changes are in `docs/handover/ibrahim/evidence/salman_changes_2026-12-11.patch` (UI redesign, the orchestrator cost fix and its test, and the I1-I6 evidence for `docs/handover/salman/evidence/`).
Apply on your own branch: `git apply docs/handover/ibrahim/evidence/salman_changes_2026-12-11.patch`, then run the UI tests (`npm test` in `services/ui`) and `pytest services/orchestrator --import-mode=importlib`.
