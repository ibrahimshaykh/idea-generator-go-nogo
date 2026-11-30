# kb -- M6 Knowledge Base (RAG)

- **Module id:** M6
- **Owner:** Ibrahim
- **Port:** 8020 (docs/PORT_MAP.md)
- **DNS:** `http://kb:8020` / `kb.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** hybrid search, rerank, citations; M6i ingestion writes here
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).
