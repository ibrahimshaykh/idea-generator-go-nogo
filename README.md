# Idea Generator with Go / No-Go (CS4032 Semester Project)

A multi-agent system that helps a student pick a project: **Discover** ideas that fit a profile and **Validate** an idea into a verdict (`GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE`, with stability `STABLE | BORDERLINE`). The language model only produces evidence-backed scores; **M11, a deterministic program with no LLM, decides the verdict.** Everything runs on Kubernetes, one container per module.

Specs: `docs/spec/*.pdf`. Build rules: `CLAUDE.md`, `OWNERSHIP.yml`, `harness/`. Two members (Ibrahim, Salman), one repository, **path ownership enforced in CI**.

## Prerequisites
Docker Desktop, kubectl, minikube >= 1.33, Python 3.12, Node 20 (UI), GNU make (`winget install ezwinports.make` on Windows), `gh` (optional). 16 GB RAM recommended (minikube 6 GB).

## Start the system from a clean clone
```bash
git clone <repo-url> && cd <repo>
cp .env.example .env && sed -i 's/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=choose-a-password/' .env
pip install -r requirements-dev.txt

# A) quick: Docker Compose (development only)
make up                         # postgres, redis, qdrant + every service that has a Dockerfile
make migrate                    # alembic upgrade heads   (needs DATABASE_URL, see env/stream-b.env.example)
curl localhost:8001/ready

# B) the real target: Kubernetes with Calico (NetworkPolicy is enforced)
make cluster                    # minikube start --cni=calico ...
minikube addons enable ingress metrics-server registry
POSTGRES_PASSWORD=choose-a-password bash scripts/create_secrets.sh   # after `kubectl apply -f k8s/namespace.yaml`
make deploy                     # builds images tagged by git SHA, applies k8s/, waits for rollouts
make thin-slice                 # gateway -> orchestrator -> kb -> scorer -> verdict -> card (expects GO, score 70.5)
bash scripts/netpol_test.sh     # non-M5 pod blocked, M5 pod allowed
```
Load data without a network: `python -m jobs.ingestion --source snapshot` (uses `data/snapshot/`). Open the UI through the Ingress: `minikube ip` -> `http://<ip>/`.

## Tests and checks
`make lint type test-guard test-a test-b`; `pytest eval/retrieval` (retrieval gate), `pytest eval/behaviour` (four replay tests, no live model), `python scripts/check_ownership.py` (ownership guard), `bash scripts/render_configmaps.sh --check`, `python scripts/check_manifests.py`.

## CI/CD
GitHub Actions `pr-checks` (8 required checks) on every PR; Jenkins for delivery (SCM polling every 2 minutes because a webhook cannot reach a laptop) and nightly evaluation: `docker compose -f scripts/jenkins/docker-compose.yml up -d` then add the kubeconfig as credential `kubeconfig-test` (never committed). See `harness/21`, `harness/22`.

## Repository map
`services/` (14 modules, each own Dockerfile/requirements) - `jobs/` (ingestion, finetune, evaluation) - `rubrics/` - `config/` - `schemas/` (frozen contracts) - `migrations/` (joint base + `app` and `kb` branches) - `k8s/` - `eval/` - `data/snapshot/` - `docs/` (report, decisions, AI log, contribution table) - `harness/` (specs and trackers).

## Data ethics
Official APIs first, robots.txt respected, per-domain rate limits and a clear User-Agent, no logins, no private data, no keys in git, every card keeps its source and URL, fetched text is treated as data. See `harness/08`, `harness/10`.
