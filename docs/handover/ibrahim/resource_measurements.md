# Stream A resource measurements (A1.9)

Minikube profile `idea-validator` on a 4-CPU laptop. Load: `services/validators/integration/e2e_validate.py` run in a loop for 150 s
(39 of 39 runs exited 0, 2.7-6 s each after the first at 12.3 s; the script then did not fail when every dimension abstained, and only the last run's output was read. A later 90 s loop with the stricter check passed 18 of 18). Sampled with `kubectl top pods`. The analyst was computing niches during the run.

| Service | Avg CPU | Peak CPU | Peak memory | Request | Limit |
|---|---|---|---|---|---|
| verdict | 34m | 151m | 34Mi | 50m / 64Mi | 500m / 160Mi |
| scorer | 46m | 146m | 36Mi | 50m / 64Mi | 500m / 160Mi |
| validators | 103m | 192m | 40Mi | 100m / 96Mi | 500m / 256Mi |
| kb | 111m | 201m | 58Mi | 100m / 128Mi | 500m / 256Mi |
| analyst | 211m | 456m | 61Mi (idle sample; clustering needs more) | 200m / 192Mi | 1000m / 512Mi |

## Finding: probe defaults caused crash loops
After a cluster restart all pods start together. With a 1 s probe timeout and a 250m CPU limit, the liveness probe killed `verdict` and
`validators` repeatedly (exit 137, up to 19 restarts) although the application logged no error. Fix: a `startupProbe` (up to 180 s), a 5 s probe
timeout, and a 500m CPU limit for `verdict` and `scorer`. After the rollout the measured run had 0 restarts.

## Not measured
Load is one sequential client. Concurrency and the ingestion CronJob peak are not measured.
