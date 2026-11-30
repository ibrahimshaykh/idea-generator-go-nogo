OWNER: JOINT
STATUS: FROZEN
RUN BY: **Salman's agent against Ibrahim's modules** (and Ibrahim's agent against Salman's thin-slice pieces for the joint checks).
SCOPE: structure, boot, thin slice.

# Evaluator Tier 1 -- Beginner (structure, boot, thin slice)

Verdict: every check prints `PASS`/`FAIL <reason>`; the tier passes only if all are PASS. Failures are returned to the owning Builder with the exact command and output (self-healing loop, CLAUDE.md section 4).

| # | Check | Command | PASS when |
|---|---|---|---|
| 1.1 | Frozen tree and skeleton | `python scripts/check_ownership.py --files $(git ls-files \| paste -sd,) --author ibrahimshaykh --branch joint/x --title "joint: x" --reviews-json /dev/null` (offline) | no `UNMATCHED PATH`; every service dir has `README.md`, `OWNER.md` |
| 1.2 | 30-file harness present, headers | `for f in harness/*.md; do head -1 $f; done` | every file begins `OWNER: Ibrahim\|Salman\|JOINT`; frozen ones carry `STATUS: FROZEN`; 00a/00b + 01..30 exist |
| 1.3 | No forbidden files | `test ! -e requirements.txt && test ! -d src && test ! -d app` | root has no `requirements.txt`, `src/`, `app/` |
| 1.4 | Lint, types, unit tests | `ruff check . && bash scripts/run_mypy.sh && pytest scripts/tests services/verdict -q --import-mode=importlib` | all green |
| 1.5 | Migrations | `alembic heads` ; `alembic upgrade heads --sql \| grep -c "CREATE TABLE"` | exactly 2 heads (`app_0001 (app)`, `kb_0001 (kb)`); 15 app+KB tables created (+`alembic_version`) |
| 1.6 | Compose boots | `docker compose config -q && make up` ; `curl localhost:8001/health` | every stub answers `/health` 200 and `/ready` 200 |
| 1.7 | Images | `docker images \| grep -E "gateway\|orchestrator\|tools\|kb\|scorer\|verdict"` ; `docker run --rm --entrypoint id gateway:<sha>` | **>= 6 distinct images**, uid 10001, tags are SHAs |
| 1.8 | Cluster CNI enforces policy | `kubectl get pods -n kube-system -l k8s-app=calico-node` ; `scripts/netpol_test.sh` | Calico Ready; non-M5 blocked, M5 works |
| 1.9 | Deploy | `make deploy` ; `kubectl get pods -n idea-validator` | all pods `Running` and `READY n/n`; probes defined (`python scripts/check_manifests.py`) |
| 1.10 | **Thin slice on Kubernetes** | `bash scripts/smoke_test.sh` | one hard-coded idea travels gateway -> orchestrator -> kb -> scorer -> verdict -> card with `score 70.5`, `GO`, six scores each with evidence ids |
| 1.11 | CI wired | `.github/workflows/pr-checks.yml` has the 8 required jobs; `Jenkinsfile` has Checkout/Build/Push/Deploy/Smoke/Eval(TimerTrigger) | `grep -c "^  [a-z-]*:$"` = 8 jobs; `grep triggeredBy Jenkinsfile` |
| 1.12 | Ownership guard works | `pytest scripts/tests/test_check_ownership.py` | all pass incl. rogue-directory rejection |
| 1.13 | Trackers split | `ls harness/00*` ; `test ! -e harness/00_TRACKER.md` | two tracker files only |
| 1.14 | UI present (from week 2) | `test -f services/ui/package.json` | exists (fails the project if absent after week 2) |
| 1.15 | Secrets hygiene | `git ls-files \| grep -E "^\.env$"` ; `grep -rIE "(api[_-]?key\|password)\s*[:=]\s*['\"][^'\"]{6,}" --include=* . \| grep -v example` | no `.env`, no hard-coded secrets |
