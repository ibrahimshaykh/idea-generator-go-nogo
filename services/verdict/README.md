# verdict -- M11 Verdict Engine

- **Module id:** M11
- **Owner:** Ibrahim
- **Port:** 8024 (docs/PORT_MAP.md)
- **DNS:** `http://verdict:8024` / `verdict.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** deterministic, zero LLM calls
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
