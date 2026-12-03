#!/usr/bin/env bash
# Build every service with a Dockerfile (local Docker), tag by git SHA, load into the minikube node (containerd-safe), apply manifests.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${TAG:-$(git rev-parse --short=7 HEAD)}"
PROFILE="${MINIKUBE_PROFILE:-idea-validator}"
for d in services/*/ jobs/ingestion/ jobs/evaluation/; do
  s=$(basename "$d")
  [ -f "$d/Dockerfile" ] || continue
  docker build -f "$d/Dockerfile" -t "$s:$TAG" .
  minikube -p "$PROFILE" image load "$s:$TAG"
done
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/_shared/
# manifests carry the literal placeholder IMAGE_TAG in `image:` fields; it is substituted at apply time (never `latest`)
for f in k8s/*.yaml; do
  case "$f" in k8s/namespace.yaml|k8s/job-*) continue;; esac
  sed "s/IMAGE_TAG/$TAG/g" "$f" | kubectl apply -f -
done
for dep in $(kubectl -n idea-validator get deploy -o name); do kubectl -n idea-validator rollout status "$dep" --timeout=240s; done
