OWNER: Salman
STATUS: FROZEN
SOURCES: Guide 4.3, 4.4, 9; Description M14

# Docker images and Compose

## One image per module, >= 6 distinct (we ship 14 service images + job images)
`kb analyst validators scorer verdict gateway ui persistence orchestrator scouts tools ideation critic agentops`; jobs reuse service images or have their own (`ingestion`, `finetune` (dev only, not deployed), `evaluation`). The thin slice already builds six: `gateway orchestrator tools kb scorer verdict`.
## Dockerfile standard (Guide 4.4, adapted to a repo-root build context so `schemas/` can be copied)
* Location `services/<name>/Dockerfile`; **build context = repo root**: `docker build -f services/<name>/Dockerfile -t <name>:<sha> .` (root `.dockerignore` keeps context small).
* **Multi-stage**: `build` stage installs `services/<name>/requirements.txt` into `/install` (`pip install --no-cache-dir --prefix=/install`); final stage copies `/install`, `schemas/`, `services/<name>/src/`.
* **Pinned**: base `python:3.12.7-slim` (digest pin allowed), all requirements `==`. UI: `node:20.18-alpine` build -> `nginxinc/nginx-unprivileged:1.27-alpine` runtime.
* **Non-root**: numeric `USER 10001` (so Kubernetes `runAsNonRoot` can verify); no secrets in layers; `EXPOSE <port from docs/PORT_MAP.md>`; port from env `PORT` with that default.
* **Tagged by commit SHA** (`<name>:${GIT_COMMIT:0:7}`); `latest` is never the only tag and never referenced by manifests. Manifests use `IMAGE_TAG` placeholder substituted at deploy.
* **Scanned**: Trivy in CI (`--exit-code 1 --severity CRITICAL`), see harness/21.
* No `localhost`, no baked URLs: service URLs only via env (docs/SERVICE_DNS.md). `HEALTHCHECK` optional (k8s probes are authoritative).
* Model weights are NOT in images: `scorer` mounts the `models` PVC filled by the `job-model-import` Job.
## Compose (development only)
Root `docker-compose.yml` (frozen) `include:`s `compose/stream-a.yml` (Ibrahim) and `compose/stream-b.yml` (Salman) and defines shared infra (Postgres 16.4, Redis 7.4, Qdrant 1.12.4). Each member adds ONLY their own services to their own fragment (service name == DNS name == image name; build `context: ..`). `make up` = `docker compose up --build -d`; `make down`; `POSTGRES_PASSWORD` required from `.env` (never committed). Run migrations with `make migrate` (`alembic upgrade heads`).
## Verify
`docker compose config` renders; `docker images` shows >= 6 images; `docker run --rm --entrypoint id <img>` shows uid 10001; `docker history` has no secrets; image sizes noted in the report.
