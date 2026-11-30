Title:     Use Calico as the local cluster CNI so NetworkPolicy is actually enforced
Status:    Accepted
Context:   The project requires that only M5 can reach the internet. Default local setups (kind's kindnet, minikube's default CNI) often accept NetworkPolicy objects without enforcing them, which would make the required test meaningless.
Options:   (1) kind default, (2) minikube default, (3) minikube with `--cni=calico`, (4) Cilium
Decision:  minikube with `--cni=calico` (docker driver). Enforcement must be verified, not assumed, with `scripts/netpol_test.sh` (status at bootstrap: Calico node Ready on profile `idea-validator`; the policy test itself is still PENDING because the host disk filled during image build -- results to be appended here): non-M5 pod fails to reach an external URL, the M5 pod succeeds, and removing default-deny makes the first call succeed.
Why:       Calico enforces standard NetworkPolicy including ipBlock egress rules; the Guide names Calico or Cilium; minikube installs it with one flag.
Cost:      About 400 MB extra RAM and a longer first start; Calico pods must be Ready before deploying.
AI use:    Options drafted by AI; the verification procedure was written and checked by us.
