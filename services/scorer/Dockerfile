# syntax=docker/dockerfile:1
# Build context = REPO ROOT.  docker build -f services/scorer/Dockerfile -t scorer:$TAG .
FROM python:3.12.7-slim AS build
WORKDIR /app
COPY services/scorer/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
# --build-arg WITH_LLAMA=1 adds the runtime for SCORER_BACKEND=model (compiled from source, a few minutes); the default image stays small
ARG WITH_LLAMA=0
RUN if [ "$WITH_LLAMA" = 1 ]; then apt-get update && apt-get install -y --no-install-recommends gcc g++ cmake make \
    && CMAKE_ARGS="-DGGML_NATIVE=OFF" pip install --no-cache-dir --prefix=/install -r requirements.txt llama-cpp-python==0.3.16; fi

FROM python:3.12.7-slim
# base image ships outdated OS libraries; take the Debian security fixes (Trivy gate: no CRITICAL)
RUN apt-get update && apt-get upgrade -y --no-install-recommends && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/scorer/src/ ./src/
USER 10001
EXPOSE 8023
ENV PORT=8023
CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT}"]
