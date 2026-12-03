#!/usr/bin/env bash
# Authenticated end-to-end smoke test. Uses a port-forward unless GATEWAY_URL is provided.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -n "${GATEWAY_URL:-}" ]; then
  exec "${PYTHON:-python}" scripts/smoke_gateway.py
fi
NS="${NS:-idea-validator}"
kubectl -n "$NS" rollout status deploy/gateway --timeout=120s
kubectl -n "$NS" port-forward svc/gateway 18001:8001 >/tmp/pf.log 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
for i in $(seq 1 30); do curl -fs http://127.0.0.1:18001/health >/dev/null && break; sleep 1; done
GATEWAY_URL=http://127.0.0.1:18001 "${PYTHON:-python}" scripts/smoke_gateway.py
