OWNER: JOINT
STATUS: FROZEN
SOURCES: Description 1.3 (both must explain the whole system); this repo's OWNERSHIP.yml

# 29 -- Workload split (Ibrahim | Salman)

## 1. Estimation method
Hours = remaining engineering hours for the owner's agent+human pair (implement + tests + Dockerfile/manifest + handover note + report text), taken from the specs in harness/05-24. Risk 1-5 (technical uncertainty / external dependency). Learning value 1-5 (breadth of course skills touched). The bootstrap commit already delivered part of Stream B's platform scope (ownership guard, `pr-checks.yml`, `Jenkinsfile`, base manifests, NetworkPolicy, stub gateway/orchestrator/tools, scripts), so the table lists **remaining** hours and shows that credit explicitly.

| Module | Gross h | Bootstrap credit | Remaining h | Risk | Learn | Owner |
|---|---|---|---|---|---|---|
| M6 Knowledge base | 28 | 1 (stub) | 27 | 4 | 5 | Ibrahim |
| M6i Ingestion + snapshot | 22 | 0 | 22 | 4 | 4 | Ibrahim |
| M7 Niche/trend/gap analyst | 20 | 0 | 20 | 4 | 4 | Ibrahim |
| M9 Validation agents | 22 | 0 | 22 | 3 | 5 | Ibrahim |
| M10 Scoring model server | 14 | 1 (stub) | 13 | 3 | 4 | Ibrahim |
| M10t Fine-tuning pipeline | 28 | 0 | 28 | 5 | 5 | Ibrahim |
| M11 Verdict engine | 26 | 1 (stub, config, ConfigMap) | 25 | 3 | 5 | Ibrahim |
| rubrics/ + registry content | 12 | 0 | 12 | 2 | 3 | Ibrahim |
| **Stream A** | **172** | 3 | **169** | avg 3.5 | avg 4.4 | |
| M1 Gateway | 18 | 2 (stub) | 16 | 2 | 3 | Salman |
| M1 UI | 24 | 0 | 24 | 3 | 3 | Salman |
| M2 Persistence/cache/migrations | 14 | 4 (base migration, key format, DDL) | 10 | 2 | 3 | Salman |
| M3 Orchestrator | 26 | 2 (stub) | 24 | 4 | 5 | Salman |
| M4 Scouts | 16 | 0 | 16 | 3 | 3 | Salman |
| M5 Tool layer | 16 | 2 (stub + NetworkPolicy) | 14 | 4 | 4 | Salman |
| M8 Idea generator agents | 20 | 0 | 20 | 4 | 5 | Salman |
| M12 Critic and guardrails | 16 | 0 | 16 | 4 | 5 | Salman |
| M13 AgenticOps | 26 | 2 (compare_baseline, Job) | 24 | 4 | 5 | Salman |
| M14 Platform | 28 | 14 (workflows, Jenkinsfile, manifests, scripts, guard) | 14 | 4 | 5 | Salman |
| **Stream B** | **204** | 26 | **178** | avg 3.4 | avg 4.1 | |
Joint (50/50, not counted): contracts, thin slice (done), merge-conflict exercise (2 h each), labelled set (10 h each), tuning (6 h each), README + report (12 h each), decision records, AI-usage log, contribution table.

## 2. Balance rule and moves
Imbalance on remaining work = |178 - 169| / ((178 + 169) / 2) = **5.2 %** (gross 204 vs 172 = 17.0 % would exceed 15 %, which is why the bootstrap credit matters). **<= 15 %: NO module moves.** Recorded moves: **none**. Reserve rule: re-measure at the Week-4 checkpoint (harness/30) with actual hours from the trackers; if the gap exceeds 15 %, move **one whole module** and document it here via a `joint/` PR. Pre-agreed candidate: **M12 Critic and Guardrails (16 h) from Stream B to Stream A** (its claim check is the dual of M9/M11 evidence discipline); enacting it requires editing OWNERSHIP.yml, CODEOWNERS (regenerated), the module header, trackers and PORT_MAP (critic port would move to Ibrahim's range, 8025) in that single joint PR. Half-modules are never moved.

## 3. Both members touch AI/agent work AND infrastructure (neither is "the DevOps one" or "the model one")
* Ibrahim also owns: `k8s/` manifests for his services, `compose/stream-a.yml`, `jobs/ingestion` CronJob manifest, `job-model-import.yaml`, ConfigMap rendering inputs, a Dockerfile per Stream-A service, CI test targets; he reviews all of Salman's infra PRs and runs Evaluator Tiers 2 and 3.
* Salman also owns agent work: M3 supervisor, M8 debate agents, M13 evaluation of agent behaviour; he labels half the verdict set, reviews Ibrahim's model/scoring PRs, and runs Evaluator Tiers 1 and 4 (live cluster).
* Pair tasks (Week 2-3): Ibrahim pairs with Salman on one infra task (Calico/NetworkPolicy test); Salman pairs with Ibrahim on one model task (hosted-label drafting + hand-checking 30 of the 90 checked examples).

## 4. Joint deliverables
Frozen contracts (harness/03,04, ports, DNS), the Stage-4 thin slice (done), merge-conflict exercise, labelled verdict set (independent dual labelling then resolution), threshold tuning, README, report, decision records, AI-usage log, signed contribution table, final audit (harness/28).

## 5. Cross-stream dependencies and the stub each side builds against (nobody waits)
| Consumer -> Provider | Contract | Stub the consumer builds against |
|---|---|---|
| gateway/orchestrator -> verdict | `POST /verdict` (harness/04, 15) | `services/verdict` stub (exists) or a recorded-JSON `FakeVerdictClient` in `services/orchestrator/tests` |
| orchestrator -> validators (M9) | `/validate-idea` | fixture returning six `DimensionScore` with ids from `data/fixtures` (Salman: `eval/behaviour/fixtures`) |
| orchestrator -> kb (M6) | `/search` | kb stub returns 3 canned `EvidenceItem` (exists) |
| M9 -> scorer (M10) | `/score` | scorer stub returns rubric-keyed scores (exists) |
| M8 (Salman) -> analyst gaps (M7) | `/gaps` | JSON file `eval/behaviour/fixtures/gaps.json` |
| M12 (Ibrahim after move) -> kb | `/cards/{id}`, `/competitors/check` | in-memory dict from snapshot |
| scouts (Salman) -> kb ingest (Ibrahim) | `POST /ingest` | write cards to `traces/`-style JSONL; kb stub accepts and echoes |
| M13 drift -> kb `/stats` | `/stats` | fixture stats JSON |
| Evaluation harness -> labelled set | `eval/labelled` | 5 sample rows committed at bootstrap of the set |
| UI -> gateway | harness/04 | MSW mock server built from harness/04 examples |
| M11 config -> ConfigMap | `scripts/render_configmaps.sh` | already generated |
Rule: a stub never returns a shape not in `schemas/`; replacing a stub with the real service requires no consumer code change.

## 6. Cross-assigned evaluator map
Tier 1 (beginner): Salman's agent on Ibrahim's modules. Tier 2 (intermediate): Ibrahim's agent on Salman's modules (F) and mutual cross-check of A-D. Tier 3 (hard): Ibrahim's agent on Salman's modules (C-J), Salman's agent on M11/fine-tuning (A-B). Tier 4 (extreme): Salman's agent on Ibrahim's live modules + joint audit. Nobody evaluates their own code.

## 7. PR review pairing and handover notes
Every PR is reviewed by the other member (harness/02). **Per-module handover note** (`docs/handover/<owner>/<module>.md`, <= 1 page, merged with the module's final PR): what it does, how to run/test, contracts, known limits, 5 viva questions with answers. The reviewer reads it and adds one question of their own.

## 8. Statement
**Ownership is delivery-only.** Both members are examined on the entire system (Description 1.3) and must be able to explain every module; owning a path means being responsible for delivering it, not for being the only one who understands it.
