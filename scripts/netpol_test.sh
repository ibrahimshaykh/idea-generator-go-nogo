#!/usr/bin/env bash
# NetworkPolicy proof (Guide 9.3): non-M5 pod FAILS to reach the internet, M5 pod SUCCEEDS. Capture the output for the report.
set -uo pipefail
NS=idea-validator
URL="${URL:-https://example.com}"
echo "== 1) non-M5 pod (gateway) -> $URL  (expected: FAIL) =="
if kubectl -n $NS exec deploy/gateway -- python -c "import urllib.request,sys; urllib.request.urlopen('$URL', timeout=5); print('REACHED')" ; then
  echo "RESULT: UNEXPECTED SUCCESS -> policy NOT enforced"; exit 1
else echo "RESULT: blocked as expected"; fi
echo "== 2) M5 pod (tools) -> $URL  (expected: SUCCESS) =="
kubectl -n $NS exec deploy/tools -- python -c "import urllib.request; print('HTTP', urllib.request.urlopen('$URL', timeout=8).status)" \
  && echo "RESULT: M5 reaches the internet as expected" || { echo "RESULT: M5 blocked -> check policy"; exit 1; }
echo "== 3) in-cluster traffic still works: gateway -> orchestrator =="
kubectl -n $NS exec deploy/gateway -- python -c "import urllib.request; print(urllib.request.urlopen('http://orchestrator:8002/health', timeout=3).read())"
