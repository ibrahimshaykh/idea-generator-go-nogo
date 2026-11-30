# scouts -- M4 Scout agents

- **Module id:** M4
- **Owner:** Salman
- **Port:** 8003 (docs/PORT_MAP.md)
- **DNS:** `http://scouts:8003` / `scouts.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** CronJob + on-demand ingestion fetchers
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
