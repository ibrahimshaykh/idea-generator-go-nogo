#!/usr/bin/env bash
# Usage: scripts/push_images.sh <tag>      env: REGISTRY (default localhost:5000), SERVICES (default: every service with a Dockerfile)
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:?commit-sha tag}"
REGISTRY="${REGISTRY:-localhost:5000}"
for d in services/*/ jobs/ingestion/ jobs/evaluation/; do
  s=$(basename "$d")
  [ -f "$d/Dockerfile" ] || continue
  docker tag "$s:$TAG" "$REGISTRY/$s:$TAG"
  docker push "$REGISTRY/$s:$TAG"
done
