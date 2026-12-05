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
