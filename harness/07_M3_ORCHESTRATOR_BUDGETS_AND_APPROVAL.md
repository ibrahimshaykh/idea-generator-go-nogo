OWNER: Salman
STATUS: FROZEN
MODULE: M3 Orchestrator -- `services/orchestrator/` (8002)
SOURCES: Description M3, 3.1, 3.2, Figures 2-3, U3-U5, U7; Guide 7, 12

# M3 -- Orchestrator, budgets and approval

## Must have (verbatim)
Parallel agents, retries and timeouts, stop at budget and ask the user, re-run only what changed, every decision traced.

## State machines (testable: pure transition function `next(state, event) -> (state, actions)`, no I/O inside)
**Validate** (Figure 3): `INTAKE -> (CLARIFY)* -> EVIDENCE -> SCORING -> FEATURES -> VERDICT -> CHALLENGE -> STABILITY -> CARD -> DONE`; terminal `FAILED`, `STOPPED_BUDGET`, `AWAITING_APPROVAL`, `AWAITING_ANSWER`.
1 Intake: validate idea+profile via M12 input rail; ask <= 3 clarifying questions (only if the answer would change a gate input or a score anchor). 2 Evidence: M6 `/search`; if thin, on-demand scout via M4 -> M5 (counts pages against budget). 3 Scorers: M9 `/validate-idea` (four scorers in parallel, inside M9). 4 Features. 5 Verdict: M11 `/verdict`. 6 Challenge: M8 Skeptic objects, M12 `/check` filters to evidence-backed objections; accepted objections are passed to M11 which applies the penalty. 7 Stability + what-if from M11. 8 Card: persist via M2, write trace summary.
**Discover** (Figure 2): `REQUEST -> NICHES (M7+M6) -> DEBATE (M8: Ideator, Gap Analyst, Skeptic, Critic; steps 3-6 repeat) -> VALIDATE(each survivor, in parallel) -> RESULT`. **Debate capped at 3 rounds** by `max_debate_rounds: 3` in config AND by a hard assertion in the transition function (round counter > 3 -> `FAILED(DEBATE_CAP)`); ideas the Skeptic defeats with evidence are dropped.

## Parallelism, retries, timeouts
* `asyncio.TaskGroup` for the four scorers' callers and for validating Discover survivors (max concurrency 4). One failed branch does not cancel siblings unless it is the evidence step.
* Retries: <= `retries.max` (2) with exponential back-off 0.5 s x 2^n + jitter; only on 502/503/504/timeouts, never on 4xx. **No unlimited retries anywhere** (Guide 12 #1): a static test greps for `while True` around client calls.
* Timeouts: tool 15 s, model 30 s, agent 60 s (`config/budgets.yaml`); every outbound call has an explicit timeout. Timeout -> trace `error="timeout"`, retry or degrade (empty evidence -> INSUFFICIENT path via M11, never a guess).

## Budgets (enforced here AND in M5)
Caps per run from `config/budgets.yaml`: `max_tokens, max_pages, max_steps, max_cost_usd`. Counters in Redis (`v1:budget:{run_id}:*`, atomic INCRBY) are checked **before** every agent step, model call, and (in M5) before every fetch. Reaching a cap: run status -> `awaiting_approval` (if the next action is a "deep search" the user may pay for) with SSE `approval_required` stating cost, spent, cap; or `stopped_budget` for hard caps (steps/tokens). **The system waits for the user's decision before exceeding the budget (U4)**; decline -> finish with what exists (verdict may become INSUFFICIENT_EVIDENCE). `approval_required_above_usd: 0.20` triggers the prompt even below the hard cap. Approvals persisted in `approvals` (run_id, action, decision).

## Re-run only what changed
Every stage output is keyed by a content hash of its inputs (`sha16(stage + inputs + rubric_version + profile_version)`) stored with the run. A what-if (U7) changes one dimension's inputs: the orchestrator recomputes only that scorer, features that depend on it, then M11 -- **not** retrieval or the other three scorers. Applying a change creates idea version n+1 (new row in `idea_versions`). A profile edit invalidates profile-dependent stages only (feasibility, learning).

## Tracing
Every decision, tool call and model call writes a `TraceRecord` (`kind: decision|tool_call|llm_call`) to M13 `POST /trace` under the run's `run_id`, with the exact Guide 2.3 fields. Decisions include: why a clarifying question was asked/skipped, why a retry happened, why the budget stopped the run, which parallel branches were skipped by cache.

## Interfaces
`POST /run`, `GET /run/{id}`, `POST /run/{id}/answer`, `POST /run/{id}/approve`, SSE source `GET /run/{id}/events`; `/health`, `/ready` (Redis + persistence + kb + verdict + validators reachable).

## Tests
State-machine table tests (every transition, illegal transitions rejected); debate cap = 3 (a 4th round is impossible); budget stop at each of the four caps with the approval event; retry limit; timeout path; re-run-only-what-changed (assert untouched stages not called via a call-recorder); parallel branches really overlap (timing with fake 100 ms agents < 250 ms total); behaviour tests share fixtures with M13 (harness/17).

## Done when
Discover and Validate run end-to-end on the cluster with live SSE; a run with `max_cost_usd=0.01` stops and asks; what-if returns v2 touching one scorer only (verified in the trace).
