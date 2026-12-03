# M2 Persistence

Internal API at `http://persistence:8008`. FastAPI routes call services for application rules. Repositories handle Postgres and Redis.

| Request | Contract |
| --- | --- |
| `POST /users` | Accepts `email` and a gateway-generated `password_hash`. Returns `user_id` and `email`. |
| `GET /users?email=` | Returns the credential record for gateway login. `GET /users/{user_id}` returns the account without the hash. |
| `GET /profiles/{user_id}`, `PUT /profiles/{user_id}` | Reads or saves a `StudentProfile` with `profile_version`. The PUT body includes the path's `user_id`. |
| `POST /ideas`, `GET /ideas?user_id=&limit=&cursor=` | Creates the idea and version 1 together or lists the user's ideas, ordered by ID. |
| `GET /ideas/{idea_id}/versions?user_id=`, `POST /ideas/{idea_id}/versions` | Reads or appends versions. POST takes `user_id` and `text`. |
| `POST /verdicts`, `GET /verdicts?user_id=&idea_id=&version=` | Stores `{user_id, card}` from M11 with evidence and scores or reads the latest card for the requested version. Omit `version` for the latest available card. |
| `PUT /approvals`, `GET /approvals?run_id=` | Records and lists run approvals. Decisions are final once approved or declined. |
| `GET/PUT /cache/{key}`, `DELETE /cache?prefix=` | Reads or stores `{value, ttl_s}` on PUT, reports `X-Cache` on GET, and can delete one user's verdict-cache prefix. |
| `/health`, `/ready`, `/metrics` | Liveness, Postgres and Redis readiness, and Prometheus hit and miss counters. |

Set `DATABASE_URL` and `REDIS_URL` in the environment. If the database URL omits its password, M2 uses `POSTGRES_PASSWORD`. Compose and the Kubernetes init container run `python -m src.migrate` from the image before starting M2. Local runs can apply both Alembic heads from the repo root with `alembic upgrade heads`, then start `uvicorn src.main:app --port 8008` from the service directory with the service directory and repo root on `PYTHONPATH`.

`app_0002` adds two history indexes. Downgrading to `app_0001` removes those indexes and preserves the underlying rows and the KB branch.

From the repo root, run `python -m pytest services/persistence/tests --import-mode=importlib`. Set `M2_TEST_DATABASE_URL` and `M2_TEST_REDIS_URL` for the integration test. The Postgres test creates and drops its own schema, and the Redis test uses uniquely scoped keys.
