#!/usr/bin/env bash
# Build every service that has a Dockerfile INTO the minikube docker daemon, tag by git SHA, apply manifests.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${TAG:-$(git rev-parse --short=7 HEAD)}"
eval "$(minikube -p minikube docker-env --shell bash)"
for d in services/*/; do
  s=$(basename "$d")
  [ -f "$d/Dockerfile" ] || continue
  docker build -f "$d/Dockerfile" -t "$s:$TAG" .
done
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/_shared/
# manifests carry the literal placeholder IMAGE_TAG in `image:` fields; it is substituted at apply time (never `latest`)
for f in k8s/*.yaml; do
  case "$f" in k8s/namespace.yaml|k8s/job-*|k8s/cronjob-*) continue;; esac
  sed "s/IMAGE_TAG/$TAG/g" "$f" | kubectl apply -f -
done
for dep in $(kubectl -n idea-validator get deploy -o name); do kubectl -n idea-validator rollout status "$dep" --timeout=180s; done
