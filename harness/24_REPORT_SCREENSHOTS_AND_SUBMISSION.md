OWNER: JOINT
STATUS: FROZEN
SOURCES: Description Section 6; Guide 11, 5

# Report, screenshots and submission pack (submit through GCR)

## 1. Repository (link must be openable by markers: add them as collaborators or make the repo public at submission)
Code, Dockerfiles, workflows, `Jenkinsfile`, `k8s/`, fine-tuning data and scripts, rubrics, evaluation sets, and a **README that lets someone else start the system** (prerequisites, `make up`, `make cluster && make deploy`, create secrets, run migrations, load snapshot, open the Ingress URL, run the tests, run Jenkins, run evaluation). `data/snapshot/` keeps the system independent of live websites.

## 2. Report PDF (<= 10 pages, screenshots not counted) -- source `docs/report/report.md`, built to `docs/report/report.pdf`
Exactly these sections, in this order:
1. **Summary and changes from the given architecture** (e.g. learning scored by the feasibility scorer, Qdrant, Calico, SSE not WebSocket, ownership guard).
2. **Modules and architecture figure** (M1-M14, M6i, M10t; redraw Figure 1 with our ports/names).
3. **Verdict design**: gates (order), weights table, thresholds, rubrics, **tuning results with BEFORE and AFTER confusion matrices** (+ separate "system GO / human NO-GO" count), **one worked example** (Description 5.4: 70.5 -> 69.87 BORDERLINE -> 73.5/73.07 stable), justification of any weight change, sensitivity definition (14 runs, proportional redistribution), `BORDERLINE` is stability.
4. **Knowledge base**: sources, **card counts** (per source/platform/niche), **retrieval results** (recall@5, MRR, ablation on >= 20 queries).
5. **Fine-tuning**: data (counts, levels, >= 60 checked, split by idea), **settings** (rank, lr, epochs, batch size), **comparison table** (base vs fine-tuned vs hosted: MAE, within-1, valid JSON, real-evidence share, latency, cost), **one case where it did not help**.
6. **AgenticOps results**: trace example, replay, budgets stopping a run, registry, evaluation result vs baseline, drift report, dashboard numbers, behaviour-test results (the four).
7. **Platform**: pipeline (Actions + Jenkins), Kubernetes design, **how requests and limits were measured** (`kubectl top` method and table), NetworkPolicy + CNI choice, rollout/rollback.
8. **Known limits and next steps** (honest: e.g. 40-idea labelled set, CPU latency, Docker-socket trade-off).
Tables/figures are text-readable; every number in the report is traceable to a file in the repo.

## 3. Screenshots with one-line captions (EXACT list; store in `docs/report/screenshots/NN_name.png`, captions in `docs/report/screenshots/CAPTIONS.md`)
| # | Screenshot | Capture how |
|---|---|---|
| 01 | **Protected `main`** settings + a **PR with required checks** listed | Settings -> Branches; a PR page showing 8 required checks |
| 02 | **The merge-conflict PR** (conflict shown, then resolved) | `docs/MERGE_CONFLICT_EXERCISE.md` capture point |
| 03 | **A green GitHub Actions run** | Actions tab |
| 04 | **A failing GitHub Actions run** | deliberate failing PR |
| 05 | **A green Jenkins run** | Blue Ocean / stage view |
| 06 | **A failing Jenkins run** (console shows "nothing promoted") | deliberate failure |
| 07 | **All pods running** | `kubectl get pods -n idea-validator -o wide` |
| 08 | **A rollout** | `kubectl rollout status deploy/gateway -n idea-validator` |
| 09 | **A rollback** | `kubectl rollout undo ...` + history |
| 10 | **The NetworkPolicy test** (fails from non-M5, works from M5) | `scripts/netpol_test.sh` |
| 11-16 | **The interface**: profile; Discover results; verdict card; challenge; what-if version 2; INSUFFICIENT EVIDENCE card | UI via Ingress |
| 17 | **A trace** | UI trace view or `GET /runs/{id}/trace` |
| 18 | **The dashboard** | agentops dashboard/Grafana |
| 19 | **A drift report** | `eval/results/drift/*.json` rendering |
| 20 | **The retrieval result** | `pytest eval/retrieval` output + metrics table |
| 21 | **The fine-tuning comparison** | `eval/finetune/RESULTS.md` |
Each screenshot has a one-line caption ("Figure N. ...") placed in the PDF's screenshot appendix.

## 4. AI-usage log and decision records
`docs/ai_usage_log.md`: table Date | Tool | What you asked for | What you changed | Why (Guide 11.2); one row per significant AI-assisted change, honest about edits. **>= 3 short decision records** (<= 1 page) in `docs/decisions/` using the Guide 11.1 template **verbatim** (Title, Status, Context, Options, Decision, Why, Cost, AI use). Planned records: (1) `0001-hybrid-search-with-rerank.md` (numbers from the ablation), (2) `0002-ownership-lock-and-split-alembic-heads.md`, (3) `0003-learning-scored-by-feasibility-scorer.md`, (4) `0004-calico-for-networkpolicy.md`, (5) `0005-sensitivity-14-runs-proportional-redistribution.md`.

## 5. Contribution table (`docs/contribution_table.md`)
Guide 11.2 table (Area | Member 1 | Member 2): modules owned, pull requests authored/reviewed, approximate hours, signature -- **signed by both members and consistent with the git history** (`scripts/contribution_report.sh` prints `git shortlog` and PR/review counts; hours are the members' own estimate and the table notes it). Because ownership is delivery-only and both are examined on everything, the table also lists who reviewed each module.

## 6. Final audit before submitting
Run harness/28 (Tier 4) and tick every item; PDF page count <= 10 excluding screenshots; `git log --oneline | wc -l` and `git shortlog -sn` consistent with the table; no secrets (`git log -p | grep -iE "api[_-]?key|password|secret"`, Gitleaks); repository opens for the markers.
