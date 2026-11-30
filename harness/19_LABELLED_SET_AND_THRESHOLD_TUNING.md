OWNER: JOINT
STATUS: FROZEN
SOURCES: Guide 10, 6.1.3, 12; Description 5.3, Section 6 (report)

# Labelled verdict set and threshold tuning

## 1. Build the labelled set (`eval/labelled/` -- joint)
* **>= 40 ideas** (target 50): each `{idea_id, idea_text, profile:{...StudentProfile}, human_verdict, human_notes, labelled_by:{ibrahim:..., salman:...}, resolved_by, resolution_note}`; idea ids prefixed `lab_`. Mix: **>= 10 clear GOs, >= 10 clear NO-GOs (incl. >= 3 gate failures: hours gap, legal blocker, clone), >= 8 borderline (score near T_go/T_no), >= 8 thin-evidence (expect INSUFFICIENT_EVIDENCE)**, and the same idea under different profiles (>= 4 pairs: "GO for 200 free hours, NO-GO for 20", Description Section 2).
* **Label independently, then resolve:** Ibrahim writes `labels_ibrahim.jsonl`, Salman writes `labels_salman.jsonl` WITHOUT seeing each other's (each commits their file via `joint/` PR only after both finished; the guard + sequential PRs keep them blind until then); a script computes Cohen's kappa and lists disagreements; both resolve each disagreement in a call, recorded in `resolution_note`. **Note who labelled what** (`labelled_by`) and keep both original label files -- the report quotes the inter-annotator agreement.
* Ideas are written/curated by hand (not taken from the training split). `eval/labelled/idea_ids.txt` is the blocklist used by the fine-tune dataset builder (**never train on these**, harness/14); labelled set is used **only for tuning and measuring**.
* Human verdicts use the four values; stability is not labelled.

## 2. Procedure (Guide 10 steps 2-4)
1. **Baseline run**: run the system (starting values `T_go 70, T_no 50, floor 1.5`, preset weights) on every labelled idea -> `eval/results/tuning/before.json` -> **confusion matrix BEFORE** (rows human, columns system, 4x4 over GO/PIVOT/NO-GO/INSUFFICIENT_EVIDENCE).
2. **Named error class**: "**system said GO where humans said NO-GO**" (the dangerous GO) is counted and reported SEPARATELY from other errors; the brief says it is worse than missing a good idea. Metrics reported: overall agreement, per-class recall, **dangerous-GO count and rate**, missed-GO count (human GO, system not GO).
3. **Tune** `T_go, T_no, floor` and weights (grid search over `T_go in [65..80 step 1]`, `T_no in [40..60 step 1]`, `floor in [1.0..2.0 step 0.25]`, plus small weight nudges <= +-5 points per dimension). Objective (lexicographic): (1) **dangerous-GO count = 0** (or minimum), (2) maximise agreement, (3) smallest change from the starting values. Scores of the six dimensions are computed once and cached (`tuning/scores.json`) so tuning is pure M11 replays (deterministic, seconds).
4. **Do not overfit:** split the labelled set 70/30 by idea (fixed seed) -- tune on 70, report both; choose the **simplest values within one standard error of the best** (round thresholds to integers, floor to 0.25); report leave-one-out agreement; if tuned values only help on the tuning half, keep starting values. Weight changes need the written justification (harness/18).
5. **Final values go in the ConfigMap source** `config/thresholds.yaml` / `config/weights.yaml` (rendered to `k8s/configmap-verdict.yaml` by `scripts/render_configmaps.sh`), the rubric_set/weights version bumps (`w2`), then re-run -> `after.json` -> **confusion matrix AFTER**. Both matrices (+ the dangerous-GO line) are in the report, together with the final values and a one-paragraph overfitting note.
6. Tuning script: `jobs/evaluation/tune_thresholds.py` (Salman implements; Ibrahim reviews the math), output `eval/results/tuning/*.json` (git-ignored) and the committed summary `docs/report/tuning_summary.md`.

## 3. Roles (joint session, Week 6)
Both members label; Ibrahim owns `labels_ibrahim.jsonl`, Salman `labels_salman.jsonl`; resolution is a joint call; tuning is run by Salman, math audited by Ibrahim; the report section is written jointly.

## 4. Tests
`eval/labelled` schema; coverage of the four categories; no `lab_` id in fine-tune data; tuning script deterministic; dangerous-GO counter on a synthetic matrix; before/after files both present for the report.
