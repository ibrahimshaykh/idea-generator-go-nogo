# Run guide -- Stream A (Ibrahim)

```bash
make up                                   # whole stack; or: docker compose up --build kb scorer verdict
pytest services/verdict -q --import-mode=importlib
python schemas/export_json_schema.py      # only on a joint/* branch
alembic revision --head kb@head -m "add kb column" --version-path migrations/versions/kb   # your branch only
bash scripts/render_configmaps.sh         # after editing config/weights.yaml or thresholds.yaml
python -m jobs.ingestion --source snapshot
```
Register new test paths in `eval/test_targets_stream_a.txt`. Ports 8020-8039 only. Handover notes go in `docs/handover/ibrahim/`.
