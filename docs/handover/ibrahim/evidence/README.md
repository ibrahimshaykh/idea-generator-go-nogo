# Platform checks (2026-12-03), Stream A laptop, stubs for the Stream B services

| Check | File | Result |
|---|---|---|
| N1 deploy and thin slice | N1_deploy.txt, N1_verify.txt | Pass: GO 70.5. The first smoke run, started during the rollout, got an empty reply; the rerun passed |
| N2 NetworkPolicy | N2_netpol.txt | Pass, including the control with all policies deleted |
| N3 rollout and rollback | N3_rollout.txt | Pass. The bad image stalled and was undone; two of the old gateway pods were not Ready at that moment |
| N4 Ingress and autoscaler | N4_ingress_hpa.txt | `/api/health` answers and the HPA shows a CPU value (it sits at the 5-replica maximum). `/` waits for the UI |
| N5 images | N5_images.txt | All services run under compose, uid 10001, no secrets in history. Trivy: 2 CRITICAL OS findings per image with no fixed version; passes with the CI flag `--ignore-unfixed` |
| N6 Jenkins | N6_jenkins_run*.txt, N6_jenkins_fixes.patch | Fails on `main` at Push. Green and failing runs obtained only with fixes that are not yet on GitHub (see below) |
| N7 resources | N7_resources.txt | Recorded, idle and after 200 thin-slice requests |

## N6 Jenkins

| Run | Source | Result |
|---|---|---|
| 1 | GitHub `main` at `4baf007` | Failed at Push: `Permission denied` on `scripts/push_images.sh`. The failure handler then ran `rollout undo` on every deployment although nothing had been deployed |
| 2 | Local copy with the three pipeline scripts made executable | Green: Build, Push, Deploy, Smoke (`GO 70.5`). Eval is skipped outside the nightly trigger |
| 3 | Local copy with `N6_jenkins_fixes.patch` and a deliberately wrong expected score | Failed at Smoke, printed `Pipeline failed, nothing promoted`, rolled back. The smoke test passed again after the rollback finished |

Conditions: the local copies existed only inside the Jenkins container and were never pushed. Jenkins ran from a temporary image with the same changes as the patched `scripts/jenkins/Dockerfile`, without a login, bound to 127.0.0.1, and was removed afterwards. A `socat` container forwarded `localhost:5000` to the minikube registry addon. The rollback guard in the patch was exercised only on the path where Deploy had run.

Screenshots: `05_jenkins_green.png`, `05_jenkins_green_console.png`, `06_jenkins_failing.png`. Repeat the runs on GitHub `main` after the patch is merged.
