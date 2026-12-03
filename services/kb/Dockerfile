# syntax=docker/dockerfile:1
# Build context = REPO ROOT.  docker build -f services/kb/Dockerfile -t kb:$TAG .
FROM python:3.12.7-slim AS build
WORKDIR /app
COPY services/kb/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
# bake the retrieval models into the image: the pod has no internet egress and a read-only root filesystem
RUN PYTHONPATH=/install/lib/python3.12/site-packages FASTEMBED_CACHE_PATH=/models python -c "from fastembed import TextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; TextEmbedding('BAAI/bge-small-en-v1.5'); TextCrossEncoder('Xenova/ms-marco-MiniLM-L-6-v2')" && chmod -R a+rX /models

FROM python:3.12.7-slim
# base image ships outdated OS libraries; take the Debian security fixes (Trivy gate: no CRITICAL)
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY --from=build /models /models
ENV FASTEMBED_CACHE_PATH=/models HF_HUB_OFFLINE=1
COPY services/kb/src/ ./src/
COPY schemas/ ./schemas/
COPY data/snapshot/ ./data/snapshot/
USER 10001
EXPOSE 8020
ENV PORT=8020
CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT}"]
