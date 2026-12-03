# M2 Persistence

M2 provides internal account and profile storage, idea history, M11 card storage, approvals, and TTL-based Redis caching on port 8008. The [service README](../../../services/persistence/README.md) lists the request contracts and startup checks. The user scope on idea and verdict requests comes from the authenticated gateway or orchestrator.

## Design and verification

- A single SQL transaction creates an idea with version 1. Appending versions locks the parent idea so concurrent requests receive distinct sequential versions.
- A repeated profile save preserves its version. A changed profile advances the version and attempts to delete the user's previous verdict cache entries. The new cache key makes older entries unreachable even if Redis is temporarily unavailable.
- Verdict writes preserve the M11 card and six scores. Retrying the same run for the same version returns the stored result. New decisions use a new run ID.
- `app_0002` adds history indexes. The downgrade drops the indexes and preserves data. Compose and Kubernetes run both Alembic branches.

Run `python -m pytest services/persistence/tests --import-mode=importlib` for the unit and service tests. The PostgreSQL and Redis integration test runs when the two `M2_TEST_*` URLs are set and is wired into CI. Live deployment and resource measurements require the cluster run.
