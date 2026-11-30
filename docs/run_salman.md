# Run guide -- Stream B (Salman)

```bash
make up                                   # whole stack; or: docker compose up --build gateway orchestrator
make cluster && make deploy && make thin-slice
alembic revision --head app@head -m "add table" --version-path migrations/versions/app        # your branch only
bash scripts/netpol_test.sh ; bash scripts/rollout_demo.sh ; bash scripts/measure_resources.sh
docker compose -f scripts/jenkins/docker-compose.yml up -d     # Jenkins on http://localhost:8080
```
Register new test paths in `eval/test_targets_stream_b.txt`. Ports 8001-8019 and 3000 only. Handover notes go in `docs/handover/salman/`.
