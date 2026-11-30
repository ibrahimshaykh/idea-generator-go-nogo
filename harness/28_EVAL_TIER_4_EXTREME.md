OWNER: JOINT
STATUS: FROZEN
RUN BY: **Salman's agent against Ibrahim's modules** (live cluster) and **both members together** for the submission audit and viva.
SCOPE: live cluster, submission pack, ownership and conflict audit, viva sheet.

# Evaluator Tier 4 -- Extreme

## A. Live cluster audit (`kubectl` against minikube + Calico, namespace `idea-validator`)
| # | Check | Command | PASS when |
|---|---|---|---|
| A1 | CNI enforces policy | `kubectl get pods -n kube-system -l k8s-app=calico-node` | Calico running; choice recorded in report |
| A2 | Everything Running | `kubectl get pods -n idea-validator` | Deployments for M1,M3,M5,M6,M7,M8,M9,M10,M11,M12,M13 (+persistence,scouts); StatefulSets postgres/redis/qdrant; all `Running`, ready |
| A3 | Probes + resources + non-root + pinned | `python scripts/check_manifests.py` and `kubectl get deploy -o yaml \| grep -c readinessProbe` | every workload has liveness+readiness, requests+limits, `runAsNonRoot`, SHA tag (no `latest`) |
| A4 | Requests/limits are MEASURED | `docs/report/resource_measurements.md` has `kubectl top` idle and load tables and the rule | present, numbers match manifests within rounding; no "placeholder" text left |
| A5 | Rollout strategy | `kubectl get deploy gateway -o jsonpath='{.spec.strategy}'` | `RollingUpdate`, `maxUnavailable: 0` |
| A6 | Rollout + rollback live | `bash scripts/rollout_demo.sh` | good image rolls out; bad image stalls with old pods serving; `rollout undo` restores; history shows revisions |
| A7 | NetworkPolicy test | `bash scripts/netpol_test.sh` + delete/restore default-deny to prove effect | non-M5 fails, M5 works, intra-cluster works, UI only reaches gateway |
| A8 | HPA | `kubectl get hpa gateway -n idea-validator` | target defined, current metrics not `<unknown>` (metrics-server on) |
| A9 | Ingress single entry | `curl http://$(minikube ip)/api/health` and `/` | gateway and UI reachable only through Ingress; services have no NodePort/LoadBalancer |
| A10 | CronJobs + Jobs | `kubectl get cronjob,job -n idea-validator` | scouts + ingestion CronJobs; `evaluation` Job completes; `model-import` Job completed (checksum ok) |
| A11 | ConfigMaps/Secrets | `kubectl get cm,secret -n idea-validator` ; `git grep -nE "POSTGRES_PASSWORD\s*[:=]\s*\S+"` | `verdict-config`, `budgets-config`, `app-secrets` exist; **no secret value in git**; kubeconfig not in repo |
| A12 | E2E real run | UI: register, profile, Discover, Validate, challenge, what-if v2, INSUFFICIENT case | each user story U1-U10 demonstrable; traces + SSE live |
| A13 | Jenkins | trigger via SCM poll (merge a trivial PR); nightly via "Build now" with TimerTrigger cause | green run; deliberately broken run stops with "nothing promoted" and nothing deployed |
| A14 | Actions | green and failing PR runs exist in history | screenshots 03/04 |
| A15 | Protected main | `gh api repos/:owner/:repo/branches/main/protection` | PRs only, 8 required checks, code-owner review, up-to-date, linear history, no force-push |
## B. Submission audit (harness/24)
Report PDF <= 10 pages excluding screenshots, exactly the 8 sections; both confusion matrices present; dangerous-GO count reported; comparison table with failing case; resource-measurement method; screenshots 01-21 with captions; >= 3 decision records in Guide 11.1 format; AI-usage log non-empty; contribution table signed by both and consistent with `git shortlog` / PR list; README starts the system from a clean clone (the evaluator runs it in a fresh directory); snapshot allows offline demo; no secrets (Gitleaks / grep).
## C. Ownership and conflict audit (Stage 2)
1. `git log --name-only --format='%an' main` -> every path touched by a commit authored by Ibrahim maps to `ibrahim` or `joint` in OWNERSHIP.yml; likewise Salman (script `scripts/audit_history.sh`-equivalent loop using `check_ownership.owner_of`). Bootstrap commit is exempt (joint author).
2. **Zero unintended conflicts**: `git log --merges` empty (linear history); PR list shows exactly **one** conflict PR and it touches only `docs/MERGE_CONFLICT_EXERCISE.md`.
3. No path in `git ls-files` unmatched by OWNERSHIP.yml (`check_ownership.py --files $(git ls-files)` passes).
4. CODEOWNERS equals generated (`python scripts/gen_codeowners.py --check`).
5. Frozen files unchanged since bootstrap except through `joint/*` merged PRs with both approvals (`git log --follow -- harness/15_* schemas/`).
6. Trackers: `harness/00a` edited only by Ibrahim's commits, `00b` only by Salman's.
7. Alembic: `alembic heads` still exactly two; each branch's revisions only in its own directory; `alembic upgrade heads` on an empty DB succeeds.
8. Ports/DNS: every `containerPort` and compose port falls in the owner's range; every URL env var matches docs/SERVICE_DNS.md.
## D. Viva defence sheet (each member answers about EVERY module -- Description 1.3)
| Module | Question both must answer | Key facts |
|---|---|---|
| M1 | Why can't the browser call the scorer? Where is the API URL set? | gateway only entrance; runtime `config.js`; NetworkPolicy ui->gateway only |
| M2 | Why is the profile version in the cache key? What happens on a rubric bump? | stale verdict survival; key format; `X-Cache` |
| M3 | What stops a runaway run? How does what-if avoid recomputing everything? | four caps, approval, content-hash stage cache, debate cap 3 |
| M4/M5 | How does the internet stay behind one door? What does the sanitiser remove? | allow-list, robots, rate limits, NetworkPolicy label, patterns |
| M6/M6i | Why hybrid + rerank? How do you avoid duplicates? How do you measure retrieval? | RRF, cross-encoder, dedupe_key, 20+ queries, baseline gate, snapshot |
| M7 | How are niches named, trend classified, gaps found? | HDBSCAN, slope + Mann-Kendall, evidence-backed gaps |
| M8 | Why 3 rounds? How are clones/hours rejected? | cap, similarity check, `0.9 x available_hours` |
| M9/M10/M10t | Why abstain? Split by idea? What did fine-tuning not fix? | evidence rule, leakage audit, LoRA settings, failure case |
| M11 | Walk the 5.4 example to 69.87 and 73.07. Why `/5`? Why proportional redistribution? Why is learning exempt from the floor? Why is BORDERLINE not a verdict? | weights x score /5; 14 runs; Figure 4 fall-through; stability vs verdict |
| M12 | Three layers of injection defence? Challenge effect on scores? | sanitiser, guard, prompt structure/tool allow-list; -0.5 cap -1.0, -0.1 conf |
| M13 | How do you replay a run? What do drift reports watch? What are the four behaviour tests? | recorded tool results; freshness/coverage/verdict shift |
| M14 | Why SCM polling? How is Trivy gated? Why Calico? Rollback proof? | webhook cannot reach laptop; exit-code 1 CRITICAL; kind default CNI; maxUnavailable 0 |
| Process | Show an ownership-guard failure and explain the lock. | `check_ownership.py` output |
PASS = A-C all green and both members answer D unaided.
