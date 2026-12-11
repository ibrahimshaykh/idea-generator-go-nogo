# I2: live UI runs behind screenshots 11 to 19 (2026-12-10, cluster deployment, scorer in rules mode)

| Screenshot | What it shows | Run id |
|---|---|---|
| 11_ui_profile.png | saved profile | - |
| 12_ui_discover.png | Discover with empty niche: 3 ideas, all GO | (UI run) |
| 13_ui_verdict_card.png | "Chat with lecture PDFs": GO 91.0 with gates, scores and evidence | run_8e8faa34c4f2431bb44a84b62c20d769 |
| 14_ui_challenge.png | challenge accepted ("Removed"): 91.0 to 88.5 | same idea |
| 15_ui_whatif_v2.png | "AI hospital" PIVOT, what-if applied as version 2: GO 87.0 | run_b8262b89625148d48c030f0d5d7fd772 (PIVOT) |
| 16_ui_insufficient.png | "Sock matcher": INSUFFICIENT EVIDENCE | run_308f342ed3d843b7b0848278599b8711 (API run of the same idea) |
| 17_trace.png | trace of the run in 13 | run_8e8faa34c4f2431bb44a84b62c20d769 |
| 18_dashboard.png | AgentOps dashboard | - |
| 19_drift_report.png | drift report built from live KB statistics: all three sources are stale | - |

Observations to know before the demo:
- Discover returned no ideas for the niche "Education technology"; with the niche empty it returned 3.
- In 16 the evidence gate fails because "differentiation" abstained, while its message talks about source counts (14 sources on 3 platforms). The wording is confusing.
