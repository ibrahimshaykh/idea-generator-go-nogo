OWNER: Salman
STATUS: LIVING (the only harness files agents may edit are the two trackers; Salman edits only this one)

# Tracker -- Salman (Stream B: Product Surface, Agent Ops and Platform)
Tick `[x]` only with evidence (PR number or command output). One checkbox per line; do not reorder (merge-conflict safety).

## Bootstrap (joint, done by the bootstrap commit)
- [x] B0.1 Workflow `pr-checks.yml`, `Jenkinsfile`, k8s base manifests, NetworkPolicy, compose fragments, scripts
- [x] B0.2 Thin-slice stubs for gateway, orchestrator, tools build and answer /health /ready

## M1 Gateway and UI (harness/05)
- [ ] B1.1 Auth (register/login JWT), profile CRUD, rate limits, validation, error envelope
- [ ] B1.2 `/discover` `/validate` `/runs/*` `/ideas/*` `/compare` `/metrics`; SSE events
- [ ] B1.3 UI: profile, chat, live progress, verdict card, approval prompt, history/compare; API base URL set at runtime
- [ ] B1.4 UI component tests wired in CI (`ui-component-tests` runs real tests)

## M2 Persistence and cache (harness/06)
- [ ] B2.1 Layered routes -> services -> repositories; `app` Alembic branch revisions
- [ ] B2.2 Redis cache keys with profile_version + rubric version; visible cache hits (header + metric + UI badge)

## M3 Orchestrator (harness/07)
- [ ] B3.1 Discover + Validate state machines; parallel agents; retries/timeouts
- [ ] B3.2 Budgets (tokens/pages/steps/cost), stop and ask; approval flow; re-run only what changed; traces for every decision

## M4 Scouts + M5 Tool layer (harness/08)
- [ ] B4.1 Scouts for >= 3 sources (HN, GitHub, Product Hunt/Reddit); CronJob + on demand; per-source limits and failure handling
- [ ] B4.2 M5: allow-list, rate limits, robots.txt, cache, sanitiser; scouts reach internet ONLY via M5
- [ ] B4.3 NetworkPolicy test captured (non-M5 fails, M5 works)

## M8 Idea generator (harness/12) and M12 Critic (harness/16)
- [ ] B5.1 Ideator/Gap Analyst/Skeptic; <= 3 rounds; every idea cites gap evidence; defeated ideas dropped
- [ ] B5.2 Critic `/check`, injection defence, input rail, approval above budget

## M13 AgenticOps (harness/17)
- [ ] B6.1 Trace store + replay command; budget enforcement in orchestrator AND tool layer
- [ ] B6.2 Prompt/rubric registry recording versions in every verdict
- [ ] B6.3 Evaluation harness (Job + nightly), drift report after ingestion, dashboard
- [ ] B6.4 Four behaviour-replay tests: invalid scorer JSON, tool timeout, empty source, poisoned page

## M14 Platform (harness/20-23)
- [ ] B7.1 One Dockerfile per module (>= 6 distinct images), `.dockerignore`, multi-stage, non-root
- [ ] B7.2 All PR checks required on protected main; Trivy CRITICAL fails
- [ ] B7.3 Jenkins container + kubeconfig credential + SCM polling; nightly eval vs baseline
- [ ] B7.4 Full manifests (Deployments, StatefulSets, CronJobs, Job, ConfigMaps, Secrets, Ingress, HPA); measured requests/limits
- [ ] B7.5 Rollout + rollback demonstrated

## Joint with Ibrahim
- [ ] J.1 Labelled set: independent labels, resolution, who-labelled-what (harness/19)
- [ ] J.2 Merge-conflict exercise (docs/MERGE_CONFLICT_EXERCISE.md)
- [ ] J.3 Report, screenshots, README; decision records; AI-usage log; contribution table signed
- [ ] J.4 Evaluator duty: Tier 1 and Tier 4 run against Ibrahim's modules (harness/25, 28)
