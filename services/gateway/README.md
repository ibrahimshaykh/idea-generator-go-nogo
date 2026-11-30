# gateway -- M1 API Gateway

- **Module id:** M1
- **Owner:** Salman
- **Port:** 8001 (docs/PORT_MAP.md)
- **DNS:** `http://gateway:8001` / `gateway.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** the only entrance; auth, rate limits, validation, SSE
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
