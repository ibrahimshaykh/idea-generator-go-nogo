# syntax=docker/dockerfile:1
FROM python:3.12.7-slim AS build
WORKDIR /app
COPY services/agentops/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.7-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/agentops/src/ ./src/
COPY schemas/ ./schemas/
COPY rubrics/ ./rubrics/
COPY prompts/ ./prompts/
RUN mkdir -p /app/traces && chown 10001:10001 /app/traces && python -m src.registry
USER 10001
EXPOSE 8007
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8007"]
