# ui -- M1 Web UI

- **Module id:** M1
- **Owner:** Salman
- **Port:** 3000 (docs/PORT_MAP.md)
- **DNS:** `http://ui:3000` / `ui.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** chat, live progress, verdict card, approvals, history
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
