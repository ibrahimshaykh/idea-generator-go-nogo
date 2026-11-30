OWNER: JOINT
STATUS: FROZEN
SOURCES: Guide 3 (interfaces), Description 2 (U1-U10), Guide 2.3

# 04 -- API contracts and probes

Names below are final; every capability in Guide 3 exists. Data bodies are the Pydantic models in `schemas/models.py` (see harness/03).
Base URL for the browser: `/api` on the Ingress (prefix stripped before the gateway). **The browser never calls any other service.**

## 1. Conventions
* JSON UTF-8. Timestamps ISO-8601 UTC. IDs: `u_*`, `idea_*`, `run_*`, `card_*`, evidence `card_*#c<n>`.
* **Error envelope (all services):** `{"error": {"code": "SNAKE_UPPER", "message": "human text", "request_id": "req_ab12", "details": {}}}`.
  Codes: 400 `BAD_REQUEST`, 401 `UNAUTHENTICATED`, 403 `FORBIDDEN`, 404 `NOT_FOUND`, 409 `CONFLICT`, 410 `RUN_EXPIRED`, 422 `VALIDATION_ERROR` / `EVIDENCE_REQUIRED` / `WEIGHTS_INVALID`, 429 `RATE_LIMITED` (+`Retry-After`), 402 `BUDGET_EXCEEDED` (run stopped, approval needed), 502 `UPSTREAM_ERROR`, 504 `UPSTREAM_TIMEOUT`, 503 `NOT_READY`.
* Every request carries/gets header `X-Request-Id`; run-bound calls also `X-Run-Id` (propagated to M13 traces).
* Auth: `Authorization: Bearer <JWT>` (HS256, 60 min, secret from `JWT_SECRET`). Internal service-to-service calls are unauthenticated inside the namespace (NetworkPolicy-protected) but must send `X-Run-Id`.
* Validation: every body is validated against its Pydantic model (`extra="forbid"`); unknown field -> 422. Max body 64 KiB; `idea_text` 20..4000 chars; `niche` <= 80; `email` RFC-5322 simple; password 10..128.
* Rate limits (gateway, per user, token bucket): auth 10/min/IP; `POST /discover` 5/min; `POST /validate` 10/min; reads 120/min; `/runs/{id}/events` 5 concurrent streams. Over limit -> 429.

## 2. Probes (EVERY service, including stubs)
| Path | Meaning | 200 when | Else |
|---|---|---|---|
| `GET /health` | **liveness**: process alive, event loop responsive. Never checks dependencies. | always | none (kubelet restarts on timeout) |
| `GET /ready` | **readiness**: can serve a real request *now* | config loaded AND mandatory dependencies reachable (DB, Redis, vector store, downstream model) | 503 `NOT_READY` with `details.failing:[...]` |
Body: `{"status":"ok","service":"<name>"}` / `{"ready":true}`. k8s: `livenessProbe` -> `/health`, `readinessProbe` -> `/ready`. A dependency outage must make a pod **unready**, never **dead**.

## 3. Public endpoints (M1 gateway)
| Method + path | Purpose | Request | Response |
|---|---|---|---|
| POST `/auth/register` | create account (U1) | `{email,password}` | 201 `{user_id,token}`; 409 duplicate email |
| POST `/auth/login` | log in | `{email,password}` | 200 `{user_id,token}`; 401 |
| GET `/profile` | read profile (U1) | - | `StudentProfile` + `profile_version` |
| PUT `/profile` | save/edit; bumps `profile_version` (invalidates cache keys) | `StudentProfile` w/o `user_id` | 200 `StudentProfile`+`profile_version` |
| POST `/discover` | start Discover (U2) | `{niche?:string, max_ideas?:1..10}` | 202 `{run_id}` |
| POST `/validate` | start Validate (U5) | `{idea_text:string, idea_id?:string, title?:string}` | 202 `{run_id, idea_id, version}` |
| GET `/runs/{id}` | status + result | - | `{run_id,status,kind,cost_usd,spent:{tokens,pages,steps},pending_question?,pending_approval?,result?}`; status in `running|awaiting_answer|awaiting_approval|done|failed|stopped_budget` |
| GET `/runs/{id}/events` | live progress (U3) SSE | `Accept: text/event-stream` | see section 5 |
| POST `/runs/{id}/answer` | answer a clarifying question (U5) | `{question_id,answer}` | 200 `{status}` |
| POST `/runs/{id}/approve` | approve/decline deep search (U4) | `{approval_id, decision:"approved"|"declined"}` | 200 `{status}`; 409 if not pending |
| POST `/ideas/{id}/challenge` | challenge a claim (U8) | `{claim_id, dimension, text}` | 200 `{claim_id, outcome:"defended"|"removed", reason, evidence_ids, verdict?}` |
| POST `/ideas/{id}/whatif` | apply a change (U7) | `{change_index?: int, apply?:{dimension,new_score}}` | 202 `{run_id, version: n+1}`; without `apply`: 200 `{what_would_make_go:[...]}` |
| GET `/ideas` | history (U9) | `?limit&cursor` | `{items:[{idea_id,title,latest_version,verdict,stability,score}],next}` |
| GET `/ideas/{id}/versions` | versions (U9) | - | `{versions:[{version,created_at,verdict,stability,score}]}` |
| GET `/compare` | compare two ideas on six dimensions (U9) | `?a=idea_1&b=idea_2` | `{dimensions:[{dimension,a:{score,confidence},b:{...}}],a_verdict,b_verdict}` |
| GET `/metrics` | Prometheus text | - | counters/histograms from section 7 |
The verdict card (U6/U10) is `result` of a finished validate run: the full `Verdict` model + `evidence:[EvidenceItem]` + `gate_detail`. INSUFFICIENT_EVIDENCE cards carry `gate_detail.evidence` stating what was missing (U10).

## 4. Internal endpoints
| Service | Endpoint | In -> Out |
|---|---|---|
| M5 tools :8004 | POST `/fetch` | `{url, source, run_id}` -> `{url, status, from_cache:bool, text (sanitised), sanitiser:{removed:int, rules:[...]}, robots:"allowed|disallowed|n/a"}`; 403 `DOMAIN_NOT_ALLOWED`, 403 `ROBOTS_DISALLOWED`, 429 `RATE_LIMITED`, 402 `BUDGET_EXCEEDED` (pages cap) |
| M6 kb :8020 | POST `/search` | `{query, filters?:{date_from,date_to,source[],niche[]}, k?:1..20, run_id}` -> `{items:[EvidenceItem+{card_name,niche,score,published_at}], freshness:{newest,oldest}, coverage:{niche_cards:int}}` |
| M6 kb | GET `/cards/{id}` | -> `IdeaCard` + sources; 404 |
| M6 kb | POST `/ingest` | `{cards:[IdeaCard], source, run_id}` -> `{added,dropped,duplicates}` (idempotent) |
| M7 analyst :8021 | GET `/niches` ; GET `/niches/{id}` ; GET `/gaps?niche=` | named niches with status `rising|flat|saturated`, monthly series, gap list `[{gap_id,niche,description,evidence_ids}]` |
| M9 validators :8022 | POST `/validate-idea` | `{idea, profile, evidence?, run_id}` -> `{scores:[DimensionScore x6], gate_inputs, features}` (runs the four scorers in parallel) |
| M10 scorer :8023 | POST `/score` | `{rubric:"demand_pain@v1", idea, evidence:[EvidenceItem], profile?, features?}` -> `DimensionScore`-shaped JSON `{score,confidence,evidence_ids,reason}` (+`abstained`); invalid output -> retry once -> hosted fallback logged in the trace (`model` reflects which answered) |
| M11 verdict :8024 | POST `/verdict` ; POST `/whatif` | harness/15 |
| M12 critic :8006 | POST `/check` | `{claims:[{claim_id,text,evidence_ids}], run_id}` -> `{results:[{claim_id,supported:bool,reason,missing_ids}]}` |
| M12 | POST `/guard/input` | `{text}` -> `{allowed:bool, reason?}` (input rail) |
| M8 ideation :8005 | POST `/debate` | `{profile, niche?, gaps:[...], max_rounds<=3, run_id}` -> `{ideas:[{idea_id,title,text,gap_ids,evidence_ids,rounds_survived}], dropped:[{title,defeated_by_evidence_ids}], rounds_used}` |
| M13 agentops :8007 | POST `/trace` ; GET `/runs/{id}/trace` ; POST `/replay/{run_id}` ; GET `/registry/{kind}/{name}` ; GET `/metrics` | `TraceRecord` in/out; replay returns the re-run's verdict and diffs |
| M2 persistence :8008 | `/users`, `/profiles/{uid}`, `/ideas`, `/ideas/{id}/versions`, `/verdicts`, `/cache/{key}` (GET/PUT with TTL), `/approvals` | CRUD with the DDL in harness/03; cache keys per harness/06 |
| M3 orchestrator :8002 | POST `/run` (`{kind, payload, user_id}` -> `{run_id}`), GET `/run/{id}`, POST `/run/{id}/answer`, POST `/run/{id}/approve` | gateway calls these; state machine in harness/07 |
| M4 scouts :8003 | POST `/scout` | `{source, query?, run_id}` -> `{fetched, cards_added}` (on demand; CronJob uses the same image with `--source`) |

## 5. Live events (U3) -- SSE `GET /runs/{id}/events`
`Content-Type: text/event-stream`; each message `id: <step_id>\nevent: <type>\ndata: <json>\n\n`; `Last-Event-ID` resumes. Heartbeat comment `: ping` every 15 s.
Event types and data: `run_started {run_id,kind}` | `agent_started {agent,step_id}` | `tool_call {agent,tool,input_summary,step_id}` | `tool_result {step_id,latency_ms,cache_hit,error?}` | `llm_call {agent,model,tokens_in,tokens_out,cost_usd}` | `spend {tokens,pages,steps,cost_usd,caps:{...}}` | `question {question_id,text,why_it_changes_result}` | `approval_required {approval_id,action,estimated_cost_usd,spent_usd,cap_usd}` | `verdict_ready {idea_id,version,verdict,stability}` | `blocked_injection {source_url,rule}` | `run_finished {status}` | `error {code,message}`.
WebSocket is NOT used. The UI must handle reconnect and de-duplicate by `id`.

## 6. Clarifying questions (U5)
Only questions that change the result: the orchestrator asks one iff the answer would move at least one gate input or one dimension score by a rubric anchor step (e.g. missing hours, unknown target user, regulated domain). Max 3 questions per run. Questions are logged as `decision` traces with the counterfactual.

## 7. Required metrics (gateway, orchestrator, tools, agentops, scorer)
`http_requests_total{service,route,status}`, `http_request_duration_seconds`, `cache_hits_total{kind}`, `cache_misses_total{kind}`, `run_cost_usd`, `agent_latency_seconds{agent}`, `model_fallback_total{model}`, `approvals_total{decision}`, `blocked_injections_total{rule}`, `budget_stops_total{cap}`, `verdicts_total{verdict,stability}`.
