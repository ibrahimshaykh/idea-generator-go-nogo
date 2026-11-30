# agentops -- M13 AgenticOps

- **Module id:** M13
- **Owner:** Salman
- **Port:** 8007 (docs/PORT_MAP.md)
- **DNS:** `http://agentops:8007` / `agentops.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** tracing, registry, evaluation, drift, dashboard
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
