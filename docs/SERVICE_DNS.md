# SERVICE DNS  (OWNER: JOINT, STATUS: FROZEN)

Kubernetes namespace: `idea-validator`. Every service is reached by its **short name inside the namespace** (`http://kb:8020`)
and by FQDN `<name>.idea-validator.svc.cluster.local`. Docker Compose uses the same short names, so URLs are identical in both
worlds. **Never hard-code `localhost` or an IP in an image; read the URL from an environment variable.**

| Service | In-cluster URL | Env var consumers read | Owner |
|---|---|---|---|
| ui | http://ui:3000 | - | Salman |
| gateway | http://gateway:8001 | `GATEWAY_URL` | Salman |
| orchestrator | http://orchestrator:8002 | `ORCHESTRATOR_URL` | Salman |
| scouts | http://scouts:8003 | `SCOUTS_URL` | Salman |
| tools (M5) | http://tools:8004 | `TOOLS_URL` | Salman |
| ideation | http://ideation:8005 | `IDEATION_URL` | Salman |
| critic | http://critic:8006 | `CRITIC_URL` | Salman |
| agentops | http://agentops:8007 | `AGENTOPS_URL` | Salman |
| persistence | http://persistence:8008 | `PERSISTENCE_URL` | Salman |
| kb | http://kb:8020 | `KB_URL` | Ibrahim |
| analyst | http://analyst:8021 | `ANALYST_URL` | Ibrahim |
| validators | http://validators:8022 | `VALIDATORS_URL` | Ibrahim |
| scorer | http://scorer:8023 | `SCORER_URL` | Ibrahim |
| verdict | http://verdict:8024 | `VERDICT_URL` | Ibrahim |
| postgres | postgres:5432 | `DATABASE_URL` (password from Secret / env, never committed) | Salman (k8s/_shared) |
| redis | redis:6379 | `REDIS_URL=redis://redis:6379/0` | Salman |
| qdrant | http://qdrant:6333 | `QDRANT_URL` | Salman |

Ingress (single entry): `/` -> ui:3000, `/api/` -> gateway:8001 (prefix stripped). The browser only ever talks to the Ingress.
