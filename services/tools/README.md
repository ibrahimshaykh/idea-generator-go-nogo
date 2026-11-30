# tools -- M5 Tool Layer

- **Module id:** M5
- **Owner:** Salman
- **Port:** 8004 (docs/PORT_MAP.md)
- **DNS:** `http://tools:8004` / `tools.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** the single controlled internet exit
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
