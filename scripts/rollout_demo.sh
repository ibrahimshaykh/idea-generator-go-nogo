#!/usr/bin/env bash
# Rollout + rollback demonstration for the report screenshots (gateway).
set -uo pipefail
NS=idea-validator
echo "== good rollout =="; kubectl -n $NS set image deploy/gateway gateway="gateway:${GOOD_TAG:?tag}"; kubectl -n $NS rollout status deploy/gateway
echo "== bad rollout (image that does not exist) =="; kubectl -n $NS set image deploy/gateway gateway=gateway:does-not-exist
kubectl -n $NS rollout status deploy/gateway --timeout=45s || echo "rollout stuck (maxUnavailable 0 kept the old pods serving)"
kubectl -n $NS get pods -l app=gateway
echo "== rollback =="; kubectl -n $NS rollout undo deploy/gateway; kubectl -n $NS rollout status deploy/gateway
kubectl -n $NS rollout history deploy/gateway
