OWNER: Ibrahim
STATUS: FROZEN
MODULE: `rubrics/`, `config/weights.yaml`, `config/rubric_versions.yaml`, `prompts/stream-a/`
SOURCES: Description 5.1, 5.3; Guide 7 (registry), 10 (rubric file)

# Rubrics, weights and the prompt registry

## 1. Six dimensions
`demand_pain, competition, differentiation, feasibility, risk, learning`, each scored **0-5** (higher is better for the student) with **confidence 0-1** and `evidence_ids`, combining **computed features** (code, from the KB) with **model judgment** under a **versioned rubric**.
| Dimension | 5 means (Description 5.1) |
|---|---|
| demand_pain | Many independent sources show the same strong, recurring problem. |
| competition | Few or weak direct competitors, so there is room to enter. |
| differentiation | A clear gap that existing products do not address. |
| feasibility | Fits the student's hours, skills and compute with margin. |
| risk | No legal, privacy, safety or platform-dependency concern. |
| learning | Teaches skills the student wants and shows well on a CV. |

## 2. Rubric file format (`rubrics/<dimension>.yaml`, Guide Section 10 exact)
```yaml
dimension: demand_pain
version: 1                      # bump on ANY change; file name stays, git history keeps the old one; registry exposes "demand_pain@v1"
scale: 0-5                      # higher is better for the student
anchors:                        # AN ANCHOR FOR EVERY SCORE 0 THROUGH 5 (all six keys present)
  5: "Five or more independent sources on 2+ platforms show the same recurring problem, with growth in the last 6 months."
  4: "Four independent sources on 2+ platforms; problem recurring; growth flat or unknown."
  3: "Two or three sources show the problem, no clear growth."
  2: "Two sources, one platform, or the problem is stated but not recurring."
  1: "A single weak or old mention."
  0: "No evidence of the problem."
features: [n_sources, n_platforms, complaint_count, trend_growth]
output_schema: score, confidence, evidence_ids, reason
abstain_rule: "If no evidence id can be cited, output abstained=true; never guess."
examples:                       # >= 1 WORKED EXAMPLE PER LEVEL (0,1,2,3,4,5) -- 6+ entries
  - { level: 5, input: "IDEA: ... EVIDENCE: [card_8f21#c2] ...", expected: { score: 5, confidence: 0.85, evidence_ids: ["card_8f21#c2", "card_77a1#c0"], reason: "..." } }
```
Each of the six files has, for its own dimension, concrete anchors tied to its **features** (so a score is partly computable): e.g. competition anchors use `n_direct_competitors`, `competitor_funding_median`, `saturation`; differentiation uses `gap_coverage`, `feature_overlap_max` and states that **3 is the duplicate-gate pass mark** ("3 = a stated gap not addressed by the closest competitor card"); feasibility anchors use `hours_margin_ratio = available_hours / estimated_effort_hours` (5: >= 1.5, 4: >= 1.25, 3: >= 1.0, 2: >= 0.8, 1: >= 0.5, 0: < 0.5) plus `skill_match_ratio` and `compute_fit`; risk lists legal/privacy/safety/platform flags (5: none, 0: hard blocker); learning anchors use overlap of idea skills with profile `interests` and goal.
CI validation (`services/validators/tests/test_rubrics.py`, also Tier-2): each file has the six keys, anchors 0-5 all present and non-empty, `scale: 0-5`, `features` non-empty, `output_schema`, `version` int >= 1, and >= 1 example for each level 0..5 whose `expected.evidence_ids` is non-empty except level-0 abstain examples.

## 3. Weights (Description 5.3) -- `config/weights.yaml` (`version: w1`)
| Goal | demand | compet. | differ. | feasib. | risk | learn. | sum |
|---|---|---|---|---|---|---|---|
| startup | 25 | 20 | 20 | 15 | 15 | 5 | 100 |
| portfolio | 15 | 15 | 15 | 25 | 10 | 20 | 100 |
| course_project | 10 | 10 | 15 | 35 | 10 | 20 | 100 |
Changing any value requires a **written justification in the report** (and a decision record) and a new `version` (`w2`); the loader refuses a row not summing to 100. Weights are chosen **only** from `profile.goal`.

## 4. Rubric set version
`config/rubric_versions.yaml`: `rubric_set: r1` + per-dimension active versions. Any rubric bump increments `rubric_set` (`r2`) in the same PR -- this value is part of every verdict/score cache key, so old cached verdicts stop being served (harness/06).

## 5. Prompt registry (shared with M13, harness/17)
`prompts/stream-a/<agent>/<name>@v<N>.md` (scorers, analyst naming) and `prompts/stream-b/<agent>/...` (ideation, critic). Header block: `name`, `version`, `owner`, `input_schema`, `output_schema`, `changelog`. **A change means a new version file and a new evaluation run** (the PR description links the eval result). Prompts for scorers embed the rubric text by reference (`{{rubric:demand_pain@v1}}`), never copy it. Every scorer prompt contains the untrusted-data clause and the abstain rule.

## 6. Done when
Six rubric files validated by the CI test; weights/thresholds committed with justification text; registry index builds; scorers cite `rubric_version` that matches `rubric_versions.yaml`; a rubric bump demonstrably invalidates cached verdicts (Tier-3).
