OWNER: Salman
STATUS: FROZEN
SOURCES: Guide 8.1, Figure 2; Description M14; Guide 4.2

# GitHub Actions -- PR gates (`.github/workflows/pr-checks.yml`)

Runs on **every pull request** (and on review events for the joint rule). **All jobs are required status checks on `main`.** The workflow YAML is never edited to add tests: streams register pytest paths in `eval/test_targets_stream_a.txt` / `..._b.txt`, executed by `scripts/run_targets.sh` inside job `verdict-tests`.
| Required check (job name) | What it runs | Fails when |
|---|---|---|
| `ownership-guard` | `scripts/check_ownership.py` + `gen_codeowners.py --check` | path of other member, unmatched path, joint rules, frozen file off `joint/*` |
| `lint` | `ruff check .` | any violation (line length 140, E,F,I,B,UP) |
| `mypy` | `scripts/run_mypy.sh` (per service `src/` + `scripts` + `schemas`) | any type error |
| `verdict-tests` | `pytest services/verdict` + stream test targets | any failure (golden tests, gates, determinism, AST no-LLM) |
| `ui-component-tests` | `npm ci && npm test -- --run` in `services/ui` | component test failure (warns while UI absent -- Tier-1 fails the project if absent after week 2) |
| `retrieval-gate` | `pytest eval/retrieval` | recall@5 or MRR **below the stored baseline** (`eval/retrieval/baseline.json`); a *skip* is treated as failure by Tier-2 |
| `docker-build-and-trivy` | builds every `services/*/Dockerfile` tagged `${{ github.sha }}`; `aquasec/trivy image --exit-code 1 --severity CRITICAL` | build error or any CRITICAL vulnerability (`exit-code: 1`, `severity: CRITICAL`) |
| `manifest-validation` | `render_configmaps.sh --check`, `kubeconform -strict`, `scripts/check_manifests.py` (probes, requests+limits, non-root, pinned tag, RollingUpdate maxUnavailable 0) | any invalid or policy-breaking manifest |
Design notes: `concurrency` cancels superseded runs; least-privilege `permissions: contents: read, pull-requests: read`; PR title/branch passed through `env:` (never interpolated into shell) to avoid injection; actions pinned to major tags; a single `docker-build-and-trivy` job loops over services so the required-check name is stable as services are added.
## Screenshots required (report)
(1) `main` protection page + a PR showing the required checks; (2) a **green** Actions run; (3) a **failing** Actions run (deliberate: a PR introducing a floor bug that breaks a golden test, or a CRITICAL-CVE base image); (4) the merge-conflict PR.
## Branch protection (Stage 5) -- settings listed in harness/02 section 2; verify with `gh api repos/:owner/:repo/branches/main/protection`.
