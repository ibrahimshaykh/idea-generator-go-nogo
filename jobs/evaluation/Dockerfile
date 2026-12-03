# syntax=docker/dockerfile:1
FROM python:3.12.7-slim AS build
RUN pip install --no-cache-dir --prefix=/install httpx==0.28.1

FROM python:3.12.7-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY jobs/evaluation/run_eval.py /app/
COPY eval/labelled/ /data/labelled/
COPY eval/behaviour/ /data/behaviour/
USER 10001
ENTRYPOINT ["python", "/app/run_eval.py"]
