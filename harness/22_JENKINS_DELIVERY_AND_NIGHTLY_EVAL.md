OWNER: Salman
STATUS: FROZEN
SOURCES: Guide 8.2, Figure 2, 7; Description M14

# Jenkins -- delivery and nightly evaluation

## Setup
Jenkins runs **in a container with access to Docker** (socket mount) and kubectl: `scripts/jenkins/docker-compose.yml` + `Dockerfile` (`docker compose -f scripts/jenkins/docker-compose.yml up -d`, UI `http://localhost:8080`). The **kubeconfig is a Jenkins credential, never in the repository**: Manage Jenkins -> Credentials -> add *Secret file* with id **`kubeconfig-test`** (for minikube use `kubectl config view --raw --minify --flatten > kc.yaml`, add it in the UI, delete the local file). Registry: local `registry:2` on `localhost:5000` (`minikube addons enable registry`, or `docker run -d -p 5000:5000 registry:2`), env `REGISTRY`.
## Trigger: webhooks cannot reach a laptop
**A GitHub webhook cannot reach Jenkins on a laptop.** Use **SCM polling every 2 minutes** (`pollSCM('H/2 * * * *')` in the Jenkinsfile; job type: Pipeline from SCM, branch `main`) -- documented in the README; ngrok tunnel is the documented alternative (not required). The nightly run uses `cron('H 2 * * *')`.
## Pipeline (`Jenkinsfile`)
`Checkout` -> `Build` (every `services/*/Dockerfile`, tag = `GIT_COMMIT.take(7)`) -> `Push` (`scripts/push_images.sh $TAG`) -> `Deploy` (apply namespace + `_shared` + manifests with `image: $REGISTRY/<svc>:$TAG`, wait for every rollout) -> `Smoke` (`scripts/smoke_test.sh`: port-forward gateway, hard-coded idea -> six scores with evidence ids -> verdict card) -> `Eval` **only when `triggeredBy 'TimerTrigger'`**: delete+apply `k8s/job-eval.yaml` with the SHA tag, `scripts/check_eval.sh` waits for the Job and runs `compare_baseline.py` against the stored baseline.
**Failure stops the pipeline and promotes nothing**: stages are sequential (a failed stage skips the rest); `post { failure { echo 'Pipeline failed, nothing promoted'; kubectl rollout undo on every deployment } }` restores the previous ReplicaSets if a rollout partially happened. The deploy uses RollingUpdate with `maxUnavailable: 0`, so a bad image never reduces capacity.
## Rollback and rollout demonstration
`scripts/rollout_demo.sh`: set a good image (`rollout status`), set a non-existent tag (rollout stalls, old pods keep serving), `kubectl rollout undo deploy/gateway`, `rollout history`. Screenshots: "a rollout and a rollback".
## Screenshots
A **green** Jenkins run (all stages) and a **failing** Jenkins run (deliberately failing smoke test or regression in nightly eval) showing "nothing promoted" in the console.
## Security
No credentials in the Jenkinsfile; `withCredentials` scopes the kubeconfig to the stages that need it; Jenkins home on a named volume; docker socket mount acknowledged as a dev-laptop trade-off in the report's known limits.
