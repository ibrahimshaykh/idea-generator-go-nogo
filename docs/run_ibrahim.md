# Run guide: Stream A (Ibrahim)

```bash
make hooks                                      # first: install the local ownership and force-push guard
bash .githooks/verify_hooks.sh

# tests and static checks (no cluster)
bash scripts/run_targets.sh
bash scripts/run_mypy.sh && ruff check .

# local containers
docker compose -f docker-compose.yml -f compose/stream-a.yml up --build kb analyst validators scorer verdict

# cluster (thin slice and platform objects: see k8s/_shared and scripts/deploy_local.sh)
TAG=$(git rev-parse --short=7 HEAD)
for s in kb analyst validators scorer verdict; do
  docker build -f services/$s/Dockerfile -t $s:$TAG . && minikube -p idea-validator image load $s:$TAG
  sed "s/IMAGE_TAG/$TAG/g" k8s/$s.yaml | kubectl apply -f -
done
docker build -f jobs/ingestion/Dockerfile -t ingestion:$TAG . && minikube -p idea-validator image load ingestion:$TAG
sed "s/IMAGE_TAG/$TAG/g" k8s/cronjob-ingestion.yaml | kubectl apply -f -

# data, niches, end to end (port-forward kb 8020, analyst 8021, validators 8022, verdict 8024 first)
python -m jobs.ingestion --source snapshot --kb http://localhost:8020
curl -X POST http://localhost:8021/recompute
VALIDATORS_URL=http://localhost:8022 VERDICT_URL=http://localhost:8024 python services/validators/integration/e2e_validate.py

# retrieval gate, fine-tuning (see jobs/finetune/COLAB.md for the GPU run)
python eval/retrieval/retrieve_runner.py
python jobs/finetune/audit_leakage.py && python jobs/finetune/train.py --dry-run

# migrations: your branch only
alembic revision --head kb@head -m "..." --version-path migrations/versions/kb
bash scripts/render_configmaps.sh               # after editing config/weights.yaml or thresholds.yaml
```
Register new test paths in `eval/test_targets_stream_a.txt`. Ports 8020-8039. Handover notes: `docs/handover/ibrahim/`.
