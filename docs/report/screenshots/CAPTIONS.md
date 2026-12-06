# Screenshot captions (one line each; files named NN_name.png in this folder)

Status: **[TBC]** = not captured yet. Existing evidence images are in `docs/handover/ibrahim/evidence/`.

| # | File | Caption | Status |
|---|---|---|---|
| 01 | 01_pr_with_required_checks.png | Figure 1. A pull request (#58) with its 9 CI checks and a requested review from the other member. | captured; the protected-`main` settings page needs admin rights (Ibrahim) [TBC] |
| 02 | 02_merge_conflict.png | Figure 2. The merge-conflict pull request, conflict shown then resolved. | [TBC] |
| 03 | 03_actions_green.png | Figure 3. A green GitHub Actions run: all 8 `pr-checks` jobs pass (PR #56). | captured |
| 04 | 04_actions_failing.png | Figure 4. A failing GitHub Actions run on a deliberate demo PR (#59, closed unmerged): lint fails on an unused import. | captured |
| 05 | 05_jenkins_green.png | Figure 5. A green Jenkins run through Build, Push, Deploy and Smoke. | captured (Ibrahim's Jenkins run, 2026-12-03, local container); repeat on current `main` if time allows |
| 06 | 06_jenkins_failing.png | Figure 6. A failing Jenkins run printing "Pipeline failed, nothing promoted". | captured (same run set, deliberately failing smoke test); repeat on current `main` if time allows |
| 07 | 07_pods_running.png | Figure 7. All pods running in namespace `idea-validator`. | captured: rendered from the saved `kubectl get pods` output in `docs/handover/ibrahim/evidence/N1_verify.txt` (2026-12-03) |
| 08 | 08_rollout.png | Figure 8. Rollout of the gateway deployment. | captured: rendered from the saved output in `evidence/N3_rollout.txt` (2026-12-03) |
| 09 | 09_rollback.png | Figure 9. Rollback with `kubectl rollout undo` and the revision history. | captured: rendered from the saved output in `evidence/N3_rollout.txt` (2026-12-03) |
| 10 | 10_networkpolicy.png | Figure 10. NetworkPolicy test: fails from a non-M5 pod, works from M5. | captured: rendered from the saved output in `evidence/N2_netpol.txt` (2026-12-03, traceback frames trimmed) |
| 11 | 11_ui_profile.png | Figure 11. Profile page. | [TBC] |
| 12 | 12_ui_discover.png | Figure 12. Discover results with verdicts. | [TBC] |
| 13 | 13_ui_verdict_card.png | Figure 13. Verdict card with gates, scores, evidence links, confidence and stability. | [TBC] |
| 14 | 14_ui_challenge.png | Figure 14. Challenge on a claim: defended or removed with evidence. | [TBC] |
| 15 | 15_ui_whatif_v2.png | Figure 15. What-would-make-GO applied, giving version 2. | [TBC] |
| 16 | 16_ui_insufficient.png | Figure 16. INSUFFICIENT EVIDENCE card stating what was missing. | [TBC] |
| 17 | 17_trace.png | Figure 17. A run trace. | [TBC] |
| 18 | 18_dashboard.png | Figure 18. The AgenticOps dashboard. | [TBC] |
| 19 | 19_drift_report.png | Figure 19. A drift report. | [TBC] |
| 20 | 20_retrieval.png | Figure 20. Retrieval result: recall@5 and MRR on 31 queries. | captured (4 tests pass; baseline recall@5 0.78, MRR 0.92) |
| 21 | 21_finetune_comparison.png | Figure 21. Fine-tuning comparison of rules, base, fine-tuned and hosted models. | [TBC] (`eval/finetune/RESULTS.md`) |
