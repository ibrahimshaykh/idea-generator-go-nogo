# Labelled verdict set (joint)

`ideas.jsonl` holds 44 hand-curated ideas (draft written with AI help, to be reviewed by both members) with a student profile each. Four pairs (`lab_037`-`lab_044`) are the same idea under a low-hours and a high-hours profile.

**Label independently.** Do NOT open `design_intent.json` (it records what each idea was designed to test and would bias you).

1. Each member copies `ideas.jsonl` to `labels_<name>.jsonl` and writes one JSON line per idea: `{"idea_id": "lab_001", "human_verdict": "GO|PIVOT|NO-GO|INSUFFICIENT_EVIDENCE", "human_notes": "..."}`.
2. Commit the two files only after both are finished.
3. `python jobs/evaluation/labelled_tools.py agreement` prints Cohen's kappa and the disagreements.
4. Resolve each disagreement together and write `resolutions.jsonl` lines `{"idea_id": ..., "human_verdict": ..., "resolution_note": ...}`.
5. `python jobs/evaluation/labelled_tools.py merge` writes `labelled.jsonl` (idea, profile, human_verdict, labelled_by, resolved_by, resolution_note), the file `run_eval.py` and `tune_thresholds.py` read.

`idea_ids.txt` is the blocklist for the fine-tuning dataset builder: never train on these ideas.
