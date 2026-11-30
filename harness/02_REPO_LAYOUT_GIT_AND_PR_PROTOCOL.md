OWNER: JOINT
STATUS: FROZEN
SOURCES: Guide 4.1, 4.2, 4.3, 11; Description 1.3, M14

# 02 -- Frozen repository layout, git and PR protocol

## 1. The frozen tree (the ONLY legal paths -- `OWNERSHIP.yml` is the machine-readable twin; the guard rejects everything else)
```
CLAUDE.md  README.md  OWNERSHIP.yml  Makefile  Jenkinsfile  docker-compose.yml  .env.example  .gitignore  .dockerignore
alembic.ini  pyproject.toml  mypy.ini  requirements-dev.txt  .pre-commit-config.yaml
.github/ CODEOWNERS PULL_REQUEST_TEMPLATE.md ISSUE_TEMPLATE/  workflows/pr-checks.yml
harness/            00a,00b trackers (living) ; 01..30 specs (FROZEN, read-only)
schemas/            models.py  export_json_schema.py  json/*.schema.json  sql/0001_initial_schema.sql        (JOINT, FROZEN)
migrations/         env.py script.py.mako  versions/0001_initial_schema.py (joint) + versions/app/ (Salman) + versions/kb/ (Ibrahim)
services/           kb analyst validators scorer verdict            (Ibrahim)
                    gateway ui persistence orchestrator scouts tools ideation critic agentops   (Salman)
                    each: README.md OWNER.md Dockerfile requirements.txt src/ tests/
jobs/               ingestion finetune (Ibrahim)   evaluation (Salman)
rubrics/            six dimension files (Ibrahim)
prompts/            stream-a/ (Ibrahim)  stream-b/ (Salman)
config/             weights.yaml thresholds.yaml rubric_versions.yaml (Ibrahim)  budgets.yaml allowlist.yaml (Salman)
eval/               retrieval finetune (Ibrahim)  behaviour (Salman)  labelled (joint)  test_targets_stream_{a,b}.txt  [results/ is git-ignored]
data/snapshot/      committed card snapshot (Ibrahim)
k8s/                one manifest per service + _shared/ (Salman only) + configmap-verdict.yaml (generated)
compose/            stream-a.yml stream-b.yml        env/ stream-a.env.example stream-b.env.example
scripts/            all helper scripts (Salman)       docs/ spec/ report/ decisions/ handover/{ibrahim,salman}/ ...
```
There is **no root `requirements.txt`, no `src/`, no `app/`, no second copy of any service under another name** (`services/knowledge_base/` is illegal; `services/kb/` is the one). Generated artefacts (`traces/ output/ eval/results/ models/ *.gguf *.safetensors`) are git-ignored.

## 2. Branch protection on `main` (applied in Stage 5, AFTER the bootstrap push)
* Require a pull request before merging; **no direct pushes**; no force pushes; no deletions; applies to admins too.
* Require approvals: 1 (the other member), **dismiss stale approvals on new commits**, **require review from Code Owners** (CODEOWNERS is generated from OWNERSHIP.yml).
* Require status checks to pass, and **require branches to be up to date before merging**. Required checks (exact job names from `.github/workflows/pr-checks.yml`):
  `ownership-guard`, `lint`, `mypy`, `verdict-tests`, `ui-component-tests`, `retrieval-gate`, `docker-build-and-trivy`, `manifest-validation`.
* **Require linear history** (squash or rebase merges only; no merge commits).
* Require conversation resolution before merging.

## 3. Branches, commits, issues
* Branch names: `feat/<module>-<what>`, `fix/<module>-<what>`, `test/...`, `chore/...`, `docs/...` for owned paths; **`joint/<what>`** for any joint/frozen path. One purpose per branch; target PR size < 400 changed lines.
* **Conventional commits**, grammar: `<type>(<scope>): <imperative summary>` with type in `feat|fix|test|docs|chore|refactor|ci|perf|build` and scope = module or area in lower-case (`verdict`, `kb`, `scouts`, `k8s`, `ci`, `harness`). Examples from Guide 4.2: `feat(verdict): add duplicate gate`, `fix(kb): dedupe by url`, `test(scouts): add source failure case`. Subject <= 72 chars. Breaking changes: `!` after scope.
* **One issue per task** (`stream-a`/`stream-b`/`joint` label, assignee = owner). The PR body contains `Closes #<n>`; the PR template has the checkboxes: ownership table pasted, tests added, harness item ticked in own tracker, AI-usage log line added if AI wrote code.
* PR title: `<type>(<scope>): ...`; joint PRs start with `joint:` (guard enforces).
* **Rebase-only policy**: contributors `git fetch origin && git rebase origin/main` (never `git merge origin/main` into a branch). Merging on GitHub uses **Rebase and merge** (or squash). Because the ownership lock keeps the two members in disjoint paths, a rebase conflict means somebody violated the lock: stop and run `python scripts/check_ownership.py`.
* **Review pairing**: every PR is reviewed by the OTHER member. Ibrahim's PRs: Salman reviews; Salman's PRs: Ibrahim reviews. The reviewer runs the PR's tests locally and reads the module spec so both can explain the whole system (Description 1.3). Reviews are never rubber-stamped: write at least one substantive comment or a "verified X by running Y" note.
* AI-usage log: every AI-written change appends one row to `docs/ai_usage_log.md` -- this file is JOINT, so rows are added via a `joint/ai-log-<name>-<n>` branch **or**, to avoid per-row joint PRs, in each member's own `docs/handover/<name>/ai_usage.md` and merged into the joint log at the weekly joint session. (Decision recorded here to keep ownership strict.)

## 4. The scheduled deliberate merge conflict (Guide 4.2)
Exactly one file may conflict: `docs/MERGE_CONFLICT_EXERCISE.md`. Procedure (full steps in that file): both members branch from the same `main` commit (`joint/conflict-a`, `joint/conflict-b`), edit the SAME line of the sacrificial file differently, open PR A and merge it, rebase PR B, resolve the conflict in the PR, push, capture the screenshot of the resolved PR (conflict banner -> resolved -> checks green). **Scheduled in Week 4 joint session (harness/30).** Any conflict anywhere else = ownership-lock violation; fix the lock cause, record it in the tracker.

## 5. Local setup (Guide 4.3)
Install Docker Desktop, kubectl, minikube (Calico CNI), Python 3.12, Node 20, `gh`. `cp .env.example .env`; `make up` for compose; `make cluster && make deploy` for Kubernetes. Settings only via env vars/ConfigMaps; `.env.example` has names, no secrets. `pre-commit install --hook-type pre-push` runs the ownership guard locally before every push.
