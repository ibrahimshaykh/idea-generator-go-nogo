# syntax=docker/dockerfile:1
FROM python:3.12.7-slim AS build
WORKDIR /app
COPY services/ideation/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.7-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/ideation/src/ ./src/
COPY schemas/ ./schemas/
COPY services/kb/src/chunking.py ./services/kb/src/chunking.py
COPY services/tools/src/sanitise.py ./services/tools/src/sanitise.py
COPY services/orchestrator/src/storage.py services/orchestrator/src/state.py ./services/orchestrator/src/
COPY config/budgets.yaml ./config/budgets.yaml
COPY prompts/stream-b/ideation/ ./prompts/stream-b/ideation/
USER 10001
EXPOSE 8005
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8005"]
