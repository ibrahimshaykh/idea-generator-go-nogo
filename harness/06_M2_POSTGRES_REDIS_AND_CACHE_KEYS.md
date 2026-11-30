OWNER: Salman
STATUS: FROZEN
MODULE: M2 Profile, Session and Cache -- `services/persistence/` (port 8008, DNS `persistence`); migrations `migrations/versions/app/`
SOURCES: Description M2, U1, U9; Guide 2, Figure 1, 12

# M2 -- Postgres, Redis and cache keys

## Must have (verbatim from Description Section 4)
Migrations. Cache keys include profile and rubric versions. Cache hits are visible. Layered backend (routes, services, repositories) as in Assignment 1.

## Design
* **Layers** (`services/persistence/src/`): `routes/` (FastAPI routers, no SQL, no business rules) -> `services/` (rules: profile_version bump, cache-key construction, idea versioning) -> `repositories/` (SQLAlchemy Core/ORM, the only code that touches Postgres/Redis). A route importing a repository directly fails the Tier-3 import-graph test.
* **Tables** (all created by joint migration `0001_initial_schema`): users, profiles, ideas, idea_versions, verdicts, dimension_scores, approvals, traces_index, conversations (+ KB tables owned by Ibrahim's branch). DDL in harness/03.
* **Two Alembic branches, `down_revision` collisions impossible by construction:**
  * `0001_initial_schema` (joint, FROZEN) creates **every table of Guide Figure 1**.
  * Branch heads created with `alembic revision --head 0001_initial_schema --branch-label app --version-path migrations/versions/app` and `... --splice --branch-label kb --version-path migrations/versions/kb`. Present heads: `app_0001 (app)` and `kb_0001 (kb)`.
  * Salman adds revisions only with `alembic revision --head app@head -m "..." --version-path migrations/versions/app`; Ibrahim only with `--head kb@head ... migrations/versions/kb`. `alembic upgrade heads` applies both; `alembic heads` must print exactly two heads (CI/Tier-1 check). Rollback: `alembic downgrade app@-1`.
  * Migrations run as a k8s init container / Job before the first rollout (`alembic upgrade heads`), `DATABASE_URL` from env.
* **Profile versioning:** `profiles.profile_version` increments on every PUT /profile that changes any field (U1: "changes later recommendations").
* **Cache keys** (exact formats in harness/03 section C). Verdict key = `v1:verdict:{user}:{idea}:{version}:p{profile_version}:r{rubric_set}:w{weights_version}:e{engine}`. `rubric_set` comes from `config/rubric_versions.yaml`; bumping any rubric changes it, so **a rubric bump invalidates every old verdict** (they become unreachable, TTL reaps them). A profile-blind key is a marked mistake (Guide 12) and is covered by a negative test.
* **Visible hits:** `GET` responses carry `X-Cache: HIT|MISS`; `cache_hits_total{kind}` / `cache_misses_total{kind}`; trace records `cache_hit=true`; the UI card shows a "cached (profile v3, rubrics r1)" badge.
* **Cache API:** `GET/PUT /cache/{key}` (PUT body `{value, ttl_s}`), `DELETE /cache?prefix=v1:verdict:{user}:` (used when the profile changes to also drop eagerly).
* `/ready` = Postgres `SELECT 1` and Redis `PING` both succeed.

## Tests (`services/persistence/tests`, registered in `eval/test_targets_stream_b.txt` when they exist)
repository CRUD against a Postgres service container; `alembic upgrade heads` on empty DB then `alembic downgrade base`; **negative test #2**: build two keys differing only in `profile_version` (and only in `rubric_set`) and assert they differ, and that a key built without them raises; hit/miss visible header test; layering import test.

## Done when
Fresh DB -> `alembic upgrade heads` creates all 15 tables + `alembic_version`; register/login/profile CRUD pass; editing the profile changes the cache key; TTLs verified with `redis-cli TTL`.
