Title:     Enforce path ownership in CI and split Alembic into two branch heads
Status:    Accepted
Context:   Two students and two autonomous agents commit to one repository in parallel. Shared files (tracker, compose, requirements, workflow YAML, Alembic `down_revision`) are the usual source of conflicts and duplicate directories.
Options:   (1) convention only, (2) CODEOWNERS only, (3) machine-readable OWNERSHIP.yml + required CI guard + split shared files and two Alembic branches
Decision:  Option 3: `OWNERSHIP.yml` with first-match globs, `scripts/check_ownership.py` as a required check (fails other-member paths AND unmatched paths), generated CODEOWNERS, split trackers/compose/env/requirements/test-targets, Alembic base `0001` plus branch heads `app` and `kb`.
Why:       A rogue directory (`services/knowledge_base/`) or a cross-edit fails the PR in CI, not at merge time; two heads make a `down_revision` collision impossible. Verified by 10 guard tests (rogue dirs, joint approvals, frozen files).
Cost:      Every new path needs a joint PR to OWNERSHIP.yml; the author's own approval is implicit on joint PRs because GitHub forbids self-approval; slightly more ceremony early on.
AI use:    Drafted by AI; the glob list and the joint-approval interpretation were reviewed and kept by us.
