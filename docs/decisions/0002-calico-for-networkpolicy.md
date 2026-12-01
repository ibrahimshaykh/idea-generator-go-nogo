Title:     Use Calico as the local cluster CNI so NetworkPolicy is actually enforced
Status:    Accepted
Context:   The project requires that only M5 can reach the internet. Default local setups (kind's kindnet, minikube's default CNI) often accept NetworkPolicy objects without enforcing them, which would make the required test meaningless.
Options:   (1) kind default, (2) minikube default, (3) minikube with `--cni=calico`, (4) Cilium
Decision:  minikube with `--cni=calico` (docker driver). Enforcement must be verified, not assumed, with `scripts/netpol_test.sh`. Verified 2026-12-01 on profile `idea-validator`, images tagged `80ee417`, probing `https://example.com`: gateway (non-M5) blocked (`URLError ... Network is unreachable`); tools (M5) `HTTP 200`; gateway -> orchestrator `/health` ok. Control: with all five policies deleted the gateway got `HTTP 200`, and after re-applying them it was blocked again. Deleting `default-deny-egress` alone does NOT open egress, because `allow-dns` also selects every pod for egress and so restricts it by itself.
Why:       Calico enforces standard NetworkPolicy including ipBlock egress rules; the Guide names Calico or Cilium; minikube installs it with one flag.
Cost:      About 400 MB extra RAM and a longer first start; Calico pods must be Ready before deploying.
AI use:    Options drafted by AI; the verification procedure was written and checked by us.
