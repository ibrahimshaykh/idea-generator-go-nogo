# syntax=docker/dockerfile:1
FROM python:3.12.7-slim AS build
WORKDIR /app
COPY services/persistence/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.7-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/persistence/src/ ./src/
COPY schemas/ ./schemas/
COPY migrations/ ./migrations/
COPY alembic.ini .
USER 10001
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8008
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8008"]
