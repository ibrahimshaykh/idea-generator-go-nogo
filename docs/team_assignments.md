# Team assignments (OWNER: JOINT)

Ownership is **delivery-only**: both members are examined on the entire system (Description 1.3). Paths: `OWNERSHIP.yml`. Contracts: `harness/03`, `04`. Workload rationale: `harness/29`.

## Ibrahim -- Stream A: Intelligence and Decision Core
* **Modules:** M6 Knowledge Base, M6i Ingestion, M7 Niche/Trend/Gap Analyst, M9 Validation agents, M10 Scoring Model server, M10t Fine-tuning pipeline, M11 Verdict Engine, `rubrics/`.
* **Owned paths:** `services/{kb,analyst,validators,scorer,verdict}/**`, `jobs/{ingestion,finetune}/**`, `rubrics/**`, `prompts/stream-a/**`, `config/{weights,thresholds,rubric_versions}.yaml`, `eval/{retrieval,finetune}/**`, `eval/test_targets_stream_a.txt`, `k8s/{kb,analyst,validators,scorer,verdict,configmap-verdict,cronjob-ingestion,job-model-import}.yaml`, `compose/stream-a.yml`, `env/stream-a.env.example`, `migrations/versions/kb/**`, `data/snapshot/**`, `docs/run_ibrahim.md`, `docs/handover/ibrahim/**`, `harness/00a_TRACKER_IBRAHIM.md`.
* **First five commands:**
  1. `git clone <repo> && cd <repo> && git switch -c feat/verdict-gates`
  2. `pip install -r requirements-dev.txt && pytest scripts/tests services/verdict eval/audits -q --import-mode=importlib`
  3. `python scripts/check_ownership.py --files services/verdict/src/main.py --author ibrahimshaykh --branch feat/verdict-gates --title "feat(verdict): x" --reviews-json /dev/null`
  4. `minikube start --cni=calico --driver=docker --cpus=4 --memory=6144 && make deploy && make thin-slice`
  5. Read `harness/15_M11_VERDICT_ENGINE_EXACT_MATH.md` then write `services/verdict/tests/test_golden_description_5_4.py` first (red), then implement.
* **Daily checklist:** `git fetch && git rebase origin/main`; tick tracker with evidence; run `make test-a lint type`; thin slice green; guard green before pushing; one small PR; review Salman's open PR; append AI-usage rows.
* **Must be able to explain about Salman's half (viva):** how the gateway is the only entrance and how the UI gets its API URL at runtime; the orchestrator state machines, budgets in two places and the approval wait; how M5 enforces allow-list/robots/rate limits/sanitiser and why NetworkPolicy needs Calico; the debate cap and clone/hours rejection in M8; the critic's three-layer injection defence and the challenge -> M11 penalty path; trace/replay/registry/evaluation/drift; Actions required checks, Jenkins polling and rollback, requests/limits measurement.

## Salman -- Stream B: Product Surface, Agent Ops and Platform
* **Modules:** M1 Gateway and UI, M2 Profile/Session/Cache, M3 Orchestrator, M4 Scouts, M5 Tool Layer, M8 Idea Generator agents, M12 Critic and Guardrails, M13 AgenticOps, M14 Platform.
* **Owned paths:** `services/{gateway,ui,persistence,orchestrator,scouts,tools,ideation,critic,agentops}/**`, `jobs/evaluation/**`, `prompts/stream-b/**`, `config/{budgets,allowlist}.yaml`, `eval/behaviour/**`, `eval/test_targets_stream_b.txt`, `k8s/_shared/**`, `k8s/{gateway,ui,persistence,orchestrator,tools,ideation,critic,agentops,cronjob-scouts,job-eval}.yaml`, `.github/workflows/**`, `Jenkinsfile`, `scripts/**`, `compose/stream-b.yml`, `env/stream-b.env.example`, `migrations/versions/app/**`, `docs/run_salman.md`, `docs/handover/salman/**`, `harness/00b_TRACKER_SALMAN.md`.
* **First five commands:**
  1. `git clone <repo> && cd <repo> && git switch -c feat/gateway-auth-profile`
  2. `pip install -r requirements-dev.txt && pytest scripts/tests -q`
  3. `docker desktop` running, then `make cluster` (Calico) and `make deploy && make thin-slice`
  4. `python scripts/check_ownership.py --files services/gateway/src/main.py --author <salman-login> --branch feat/gateway-auth-profile --title "feat(gateway): x" --reviews-json /dev/null`
  5. Read `harness/05_M1_GATEWAY_AND_WEB_UI.md` and `harness/04_API_CONTRACTS_AND_PROBES.md`, write the gateway auth tests first.
* **Daily checklist:** same as Ibrahim with `make test-b`; also `python scripts/check_manifests.py` and `bash scripts/render_configmaps.sh --check` when touching k8s/config; keep `.github/workflows/pr-checks.yml` untouched except platform work.
* **Must be able to explain about Ibrahim's half (viva):** every M11 step (the 70.5 / 69.87 / 73.07 walk-through, `/5`, proportional redistribution, floor on five dimensions, BORDERLINE as stability, 14 runs, confidence formula, challenge penalty); hybrid search + rerank + RRF and how retrieval is measured; dedupe/idempotent ingestion and the snapshot; niche clustering and gap mining; four scorers, abstention and evidence ids; the fine-tuning dataset (split by idea, leakage rule, hand-checked 60), LoRA settings and the comparison + failure case; the rubric format.

## Shared
Both: frozen contracts, labelled set (independent labels), tuning, merge-conflict exercise, README, report, decision records, AI-usage log, signed contribution table.
