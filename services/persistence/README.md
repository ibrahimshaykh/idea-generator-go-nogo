# persistence -- M2 Profile, Session and Cache

- **Module id:** M2
- **Owner:** Salman
- **Port:** 8008 (docs/PORT_MAP.md)
- **DNS:** `http://persistence:8008` / `persistence.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** Postgres + Redis, migrations, cache keys
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
