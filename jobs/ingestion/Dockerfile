# syntax=docker/dockerfile:1
# Build context = REPO ROOT.  docker build -f jobs/ingestion/Dockerfile -t ingestion:$TAG .
FROM python:3.12.7-slim AS build
WORKDIR /app
COPY jobs/ingestion/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.7-slim
# base image ships outdated OS libraries; take the Debian security fixes (Trivy gate: no CRITICAL)
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY jobs/ingestion/ ./jobs/ingestion/
COPY schemas/ ./schemas/
COPY data/snapshot/ ./data/snapshot/
USER 10001
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "jobs.ingestion.daily"]
