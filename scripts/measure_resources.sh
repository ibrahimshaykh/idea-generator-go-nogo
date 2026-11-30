#!/usr/bin/env bash
# Measures real CPU/memory under load so requests/limits come from data, not guesses (needs metrics-server).
# Usage: scripts/measure_resources.sh [requests=200] ; appends to docs/report/resource_measurements.md
set -euo pipefail
NS=idea-validator; N="${1:-200}"
out=docs/report/resource_measurements.md
{
  echo "## Measurement $(date -u +%FT%TZ)  (idle)"; kubectl top pods -n $NS
  kubectl -n $NS port-forward svc/gateway 18001:8001 >/dev/null 2>&1 & PF=$!
  sleep 3
  for i in $(seq 1 "$N"); do curl -fs -X POST localhost:18001/validate >/dev/null || true; done
  kill $PF
  echo; echo "## after $N thin-slice requests"; kubectl top pods -n $NS
  echo; echo "Rule: request = observed p50 rounded up to 10m/16Mi; limit = max(2 x request, observed peak x 1.3)."
} | tee -a "$out"
