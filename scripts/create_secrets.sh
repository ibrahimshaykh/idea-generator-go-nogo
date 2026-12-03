#!/usr/bin/env bash
# Creates Secret app-secrets from the environment (never from a committed file). Idempotent.
# Usage: POSTGRES_PASSWORD=... [JWT_SECRET=...] [HOSTED_MODEL_API_KEY=...] scripts/create_secrets.sh
set -euo pipefail
: "${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD}"
kubectl -n idea-validator create secret generic app-secrets \
  --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  --from-literal=JWT_SECRET="${JWT_SECRET:-$(head -c 24 /dev/urandom | base64)}" \
  --from-literal=HOSTED_MODEL_API_KEY="${HOSTED_MODEL_API_KEY:-}" \
  --from-literal=GITHUB_TOKEN="${GITHUB_TOKEN:-}" \
  --from-literal=REDDIT_ACCESS_TOKEN="${REDDIT_ACCESS_TOKEN:-}" \
  --dry-run=client -o yaml | kubectl apply -f -
