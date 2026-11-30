OWNER: Salman
STATUS: FROZEN
SOURCES: Guide 9, 9.1-9.3, Figure 3; Description M14, M5

# Kubernetes objects and NetworkPolicy

Namespace **`idea-validator`** (`k8s/namespace.yaml`). One manifest file per service, named after the service (owner edits only their own); all cluster-wide and stateful objects in `k8s/_shared/` (Salman only). `kubectl apply -f k8s/namespace.yaml && kubectl apply -f k8s/_shared/ && for f in k8s/*.yaml; do sed s/IMAGE_TAG/<sha>/ $f | kubectl apply -f -; done` (== `make deploy`).

## Objects (Guide 9.1)
| Object | Used for | File |
|---|---|---|
| Deployment + Service | M1 `gateway`(+`ui`), M3 `orchestrator`, M5 `tools`, M6 `kb`, M7 `analyst`, M8 `ideation`, M9 `validators`, M10 `scorer`, M11 `verdict`, M12 `critic`, M13 `agentops`, M2 `persistence`, M4 `scouts` (on-demand API) | `k8s/<service>.yaml` |
| StatefulSet + PVC | `postgres`, `redis` (AOF), `qdrant` (vector store); PVC `models` for M10 weights, PVC `traces` for M13 | `k8s/_shared/stateful.yaml` |
| CronJob | `scouts-hn`, `scouts-github`, `scouts-producthunt|reddit` (every 6 h / daily), `ingestion` + freshness check (daily) | `k8s/cronjob-scouts.yaml`, `k8s/cronjob-ingestion.yaml` |
| Job | `evaluation` (nightly via Jenkins), `model-import` (download + sha256-verify the fine-tuned weights release asset into PVC) | `k8s/job-eval.yaml`, `k8s/job-model-import.yaml` |
| ConfigMap | `verdict-config` (weights, thresholds, floors, rubric versions; **generated** by `scripts/render_configmaps.sh` from `config/*.yaml` -> `k8s/configmap-verdict.yaml`), `budgets-config` (budgets, allow-list; `k8s/_shared/configmap-budgets.yaml`) | generated |
| Secret | `app-secrets`: `POSTGRES_PASSWORD, JWT_SECRET, HOSTED_MODEL_API_KEY, GITHUB_TOKEN, REDDIT_*, PRODUCTHUNT_TOKEN` -- created by `scripts/create_secrets.sh` from the environment, **never committed** | - |
| Ingress | **single entry**: `/` -> `ui:3000`, `/api/` -> `gateway:8001` (nginx, `minikube addons enable ingress`) | `k8s/_shared/ingress-hpa.yaml` |
| HPA | on **gateway** (CPU 70 %, 2-5 replicas; needs `minikube addons enable metrics-server`) | `k8s/_shared/ingress-hpa.yaml` |
| NetworkPolicy | see below | `k8s/_shared/networkpolicy.yaml` |

## Every workload (enforced by `scripts/check_manifests.py` in CI)
* **liveness** (`/health`) and **readiness** (`/ready`) probes (exec probes for Postgres/Redis, tcp for Qdrant);
* **requests AND limits taken from our own `kubectl top` measurements**: `scripts/measure_resources.sh` records idle and under-load numbers into `docs/report/resource_measurements.md`; rule: request = observed p50 rounded up (10m CPU / 16Mi), limit = max(2 x request, observed peak x 1.3); the report states the method (placeholders in the thin slice are explicitly labelled until measured);
* **non-root** (`runAsNonRoot: true`, uid 10001, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `readOnlyRootFilesystem: true` for stateless services, `seccompProfile: RuntimeDefault`, `automountServiceAccountToken: false`);
* **pinned, commit-SHA-tagged images, never only `latest`**;
* labels `app: <name>`, `part-of: idea-validator`; network labels `egress-intra: "true"` (talks to other services) and `egress-internet: "true"` (**only** `tools`).
* **Rollout:** `strategy: RollingUpdate`, **`maxUnavailable: 0`**, `maxSurge: 1`; demonstrate `kubectl rollout status deploy/gateway -n idea-validator` and `kubectl rollout undo deploy/gateway -n idea-validator` (`scripts/rollout_demo.sh`).
* **Observability:** traces to stdout as JSON lines + trace volume, `/metrics`, dashboard.

## NetworkPolicy (Guide 9.3) -- the CNI must actually enforce it
**kind's and minikube's default CNIs often do NOT enforce NetworkPolicy. We mandate Calico:** `minikube start --cni=calico --driver=docker --cpus=4 --memory=6144` (`make cluster`); verify `kubectl get pods -n kube-system -l k8s-app=calico-node` Ready. **Record the choice (Calico v3.x, why) in the report.** (Cilium is the acceptable alternative.)
Policies (all in namespace `idea-validator`): `default-deny-egress` (podSelector `{}`, Egress); `allow-dns` (to kube-system TCP/UDP 53); `allow-intra-namespace` (pods labelled `egress-intra=true` may reach any pod in the namespace = inter-service traffic); `ui-to-gateway-only` (UI egress only to `app=gateway:8001` -> **UI reaches the API only**); **`allow-internet-m5-only`** (pods labelled `egress-internet=true` -> `0.0.0.0/0` except RFC1918/link-local, TCP 80/443). The scouts and every other service reach the internet **only by calling `tools:8004`**.
**Test the policy and capture both outputs** with `scripts/netpol_test.sh` (screenshot "the NetworkPolicy test"): (1) `kubectl exec deploy/gateway -- python -c "urllib.request.urlopen('https://example.com', timeout=5)"` **fails** (timeout); (2) `kubectl exec deploy/tools -- ...` **works** (HTTP 200); (3) gateway -> orchestrator still works. Also prove enforcement is real: temporarily delete `default-deny-egress` and show (1) now succeeds, then re-apply.

## Local cluster bring-up (documented in README)
`minikube start --cni=calico ...`; `minikube addons enable ingress metrics-server registry`; `make deploy`; `kubectl get pods -n idea-validator` all `Running 1/1`; screenshot "all pods running".
