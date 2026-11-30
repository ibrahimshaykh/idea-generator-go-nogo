# critic -- M12 Critic and Guardrails

- **Module id:** M12
- **Owner:** Salman
- **Port:** 8006 (docs/PORT_MAP.md)
- **DNS:** `http://critic:8006` / `critic.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** claim check, injection defence, input rail
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
