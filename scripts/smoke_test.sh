#!/usr/bin/env bash
# Thin end-to-end smoke test: one hard-coded idea travels gateway -> orchestrator -> kb/scorer -> verdict -> verdict card.
# Runs against the cluster through a port-forward (the gateway is the only entrance). Exits non-zero on any failure.
set -euo pipefail
NS="${NS:-idea-validator}"
kubectl -n "$NS" rollout status deploy/gateway --timeout=120s
kubectl -n "$NS" port-forward svc/gateway 18001:8001 >/tmp/pf.log 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
for i in $(seq 1 30); do curl -fs localhost:18001/ready >/dev/null && break; sleep 1; done
curl -fs localhost:18001/health >/dev/null
RID=$(curl -fs -X POST localhost:18001/validate | python -c "import sys,json;print(json.load(sys.stdin)['run_id'])")
CARD=$(curl -fs "localhost:18001/runs/$RID")
echo "$CARD" | python -c "
import sys, json
d = json.load(sys.stdin)
v = d['verdict_card']
assert len(d['scores']) == 6, 'six scores expected'
assert all(s['evidence_ids'] for s in d['scores']), 'every score cites evidence'
assert v['verdict'] == 'GO' and abs(v['score'] - 70.5) < 0.05, v
print('SMOKE OK', v)"
