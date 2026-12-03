# syntax=docker/dockerfile:1
# Build context = REPO ROOT.  docker build -f services/tools/Dockerfile -t tools:$TAG .
FROM python:3.12.7-slim AS build
WORKDIR /app
COPY services/tools/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.7-slim
# base image ships outdated OS libraries; take the Debian security fixes (Trivy gate: no CRITICAL)
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/tools/src/ ./src/
COPY schemas/ ./schemas/
COPY config/allowlist.yaml config/budgets.yaml ./config/
USER 10001
EXPOSE 8004
ENV PORT=8004
CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT}"]
