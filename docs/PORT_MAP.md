# PORT MAP  (OWNER: JOINT, STATUS: FROZEN)

No agent may pick a port outside its own range. Container port == Service port == this table. Compose publishes the same numbers on the host.

| Range | Owner | Port | Module | Service / image name |
|---|---|---|---|---|
| standard | shared infra | 5432 | M2 Postgres | `postgres` |
| standard | shared infra | 6379 | M2 Redis | `redis` |
| standard | shared infra | 6333 | M6 vector store (Qdrant) | `qdrant` |
| UI | Salman | 3000 | M1 Web UI | `ui` |
| 8001-8019 | Salman | 8001 | M1 API gateway | `gateway` |
| | Salman | 8002 | M3 Orchestrator | `orchestrator` |
| | Salman | 8003 | M4 Scouts (on-demand API; CronJobs reuse the image) | `scouts` |
| | Salman | 8004 | M5 Tool layer (the only internet exit) | `tools` |
| | Salman | 8005 | M8 Idea generator agents | `ideation` |
| | Salman | 8006 | M12 Critic and guardrails | `critic` |
| | Salman | 8007 | M13 AgenticOps (traces, registry, dashboard, /metrics) | `agentops` |
| | Salman | 8008 | M2 Profile/session/cache service | `persistence` |
| | Salman | 8009-8019 | reserved for Salman | - |
| 8020-8039 | Ibrahim | 8020 | M6 Knowledge base | `kb` |
| | Ibrahim | 8021 | M7 Niche and trend analyst | `analyst` |
| | Ibrahim | 8022 | M9 Validation agents | `validators` |
| | Ibrahim | 8023 | M10 Scoring model server | `scorer` |
| | Ibrahim | 8024 | M11 Verdict engine | `verdict` |
| | Ibrahim | 8025-8039 | reserved for Ibrahim | - |

Jobs (ingestion, finetune, evaluation) and CronJobs expose no port.
