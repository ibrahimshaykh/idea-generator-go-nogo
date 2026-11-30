# scorer -- M10 Scoring Model server

- **Module id:** M10
- **Owner:** Ibrahim
- **Port:** 8023 (docs/PORT_MAP.md)
- **DNS:** `http://scorer:8023` / `scorer.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** fine-tuned 1B-3B model behind POST /score
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
