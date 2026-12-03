#!/usr/bin/env bash
# Waits for the evaluation Job, then compares results with the stored baseline. Non-zero = pipeline fails, nothing promoted.
set -euo pipefail
NS="${NS:-idea-validator}"
kubectl -n "$NS" wait --for=condition=complete job/evaluation --timeout=900s
kubectl -n "$NS" logs job/evaluation > eval_result.log
"${PYTHON:-python}" jobs/evaluation/compare_baseline.py --result eval_result.log --baseline eval/behaviour/baseline.json
