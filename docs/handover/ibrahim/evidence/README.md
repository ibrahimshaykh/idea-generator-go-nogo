# Platform checks (2026-12-03), Stream A laptop, stubs for the Stream B services

| Check | File | Result |
|---|---|---|
| N1 deploy and thin slice | N1_deploy.txt, N1_verify.txt | Pass: GO 70.5. The first smoke run, started during the rollout, got an empty reply; the rerun passed |
| N2 NetworkPolicy | N2_netpol.txt | Pass, including the control with all policies deleted |
| N3 rollout and rollback | N3_rollout.txt | Pass. The bad image stalled and was undone; two of the old gateway pods were not Ready at that moment |
| N4 Ingress and autoscaler | N4_ingress_hpa.txt | `/api/health` answers and the HPA shows a CPU value (it sits at the 5-replica maximum). `/` waits for the UI |
| N5 images | N5_images.txt | All services run under compose, uid 10001, no secrets in history. Trivy: 2 CRITICAL OS findings per image with no fixed version; passes with the CI flag `--ignore-unfixed` |
| N6 Jenkins | not run | Needs a GitHub credential in Jenkins and decisions on Stream B files |
| N7 resources | N7_resources.txt | Recorded, idle and after 200 thin-slice requests |

Screenshots are not included.
