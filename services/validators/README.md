# validators -- M9 Validation agents

- **Module id:** M9
- **Owner:** Ibrahim
- **Port:** 8022 (docs/PORT_MAP.md)
- **DNS:** `http://validators:8022` / `validators.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** four parallel scorers
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
