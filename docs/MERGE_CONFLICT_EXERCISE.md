# Merge-conflict exercise (Guide 4.2) -- the ONLY sanctioned conflict

**This is the only file in the repository where a merge conflict is intended.** Any conflict anywhere else means the ownership lock was violated: stop, run `python scripts/check_ownership.py`, and fix the cause.
Owner: JOINT. Scheduled: Week 4, Friday joint session (harness/30, issue J-2). Screenshot required: report item 02.

## Sacrificial section (both members edit ONLY the line marked `CONFLICT-LINE`)
```
Team motto: CONFLICT-LINE original text before the exercise
```

## Steps
1. Both members: `git fetch origin && git switch main && git pull --rebase`. Confirm the same `git rev-parse HEAD`.
2. **Ibrahim**: `git switch -c joint/conflict-a`; change the `Team motto:` line to `Team motto: ship it stable (Ibrahim)`; commit `docs(exercise): ibrahim edits the motto`; push; open PR A titled `joint: conflict exercise A`.
3. **Salman** (same base commit, do not pull A yet): `git switch -c joint/conflict-b`; change the **same line** to `Team motto: ship it fast (Salman)`; commit `docs(exercise): salman edits the motto`; push; open PR B titled `joint: conflict exercise B`.
4. Both PRs need `joint:` title, the `joint/*` branch and the other member's approval (the guard allows the author's own approval to be implicit). Review and merge **PR A** (rebase and merge).
5. PR B now shows "This branch has conflicts that must be resolved" -- **capture screenshot 02a here** (PR page with the conflict banner and the conflicting file list).
6. Salman resolves in the PR workflow: `git fetch origin && git rebase origin/main` -> conflict in this file -> edit to the agreed final line `Team motto: ship it stable and fast`, `git add docs/MERGE_CONFLICT_EXERCISE.md && git rebase --continue` -> `git push --force-with-lease` (own branch only).
7. Checks re-run green and PR B is mergeable: **capture screenshot 02b** (resolved PR with green required checks and the "Resolved conflicts" commit/conversation). Merge PR B.
8. Reset the sacrificial line to the original text in a follow-up `joint:` PR if the exercise must be repeatable, and record the exercise in `docs/ai_usage_log.md`-style notes (what each learned).
9. Verify linear history: `git log --oneline --graph | head` shows no merge commits.

## Rules
* Do not create any other deliberate conflict. Do not edit other lines of this file during the exercise.
* The final line stays in the file permanently as evidence.
