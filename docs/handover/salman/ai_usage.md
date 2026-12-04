# Stream B AI usage

| Date | Tool | Work | Verification |
| --- | --- | --- | --- |
| 2026-12-03 | Codex | Applied the Salman login change, fixed the unset-login test, registered the scouts manifest, pinned Redis, JWT, and password-hashing dependencies, and fixed branch lookup on CI review events. | Ownership tests, CODEOWNERS generation, registered test targets, lint, and manifest checks passed locally. |
| 2026-12-03 | Codex | Implemented M2 storage routes, versioned caching, the app history-index migration, and service deployment wiring. | Added cache and layering tests and a Postgres and Redis integration test covering migration and CRUD. |
| 2026-12-03 | Codex | Implemented JWT authentication and the Gateway API, Validate and Discover orchestration, SSE progress, and the React client. | Gateway and workflow tests, real M11 integration, Node 20 component tests and build, and a browser flow with API fixtures. |
| 2026-12-03 | Codex | Implemented controlled fetching, injection sanitisation, and on-demand and scheduled scouts for Hacker News, GitHub, and Reddit. | Fetch policy tests, 24 sanitiser corpus cases, parser tests and a partial-run circuit breaker test. |
| 2026-12-04 | Codex | Implemented evidence rails, bounded ideation, trace storage, verdict replay, registry, drift, dashboard, evaluation, and delivery wiring. | Focused service tests, four behaviour replay tests, evaluation scoring, and manifest and registry validation. |
| 2026-12-04 | Codex | Corrected single-platform validation evidence, same-input verdict caching, ingestion tool routes, and scout budget error propagation. | Replayed the audited request and covered cache misses after edits, the exact ingestion routes, and token, page, step, and cost stops. Hosted scorer and optional entailment usage accounting remain open. |
