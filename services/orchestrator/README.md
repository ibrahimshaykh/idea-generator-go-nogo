# orchestrator -- M3 Orchestrator

- **Module id:** M3
- **Owner:** Salman
- **Port:** 8002 (docs/PORT_MAP.md)
- **DNS:** `http://orchestrator:8002` / `orchestrator.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** Discover/Validate state machines, budgets, approval
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
