OWNER: Salman
STATUS: FROZEN
MODULE: M1 Web UI and API Gateway -- `services/gateway/` (8001), `services/ui/` (3000)
SOURCES: Description M1, U1-U10, Figures 1-3; Guide 3, 12

# M1 -- Gateway and Web UI

## Must have (verbatim)
API address set at runtime, login, rate limits, input validation, component tests.

## Gateway (`services/gateway`, FastAPI)
* **The only entrance.** Implements every public endpoint in harness/04 section 3; talks to M3 (`/run`), M2 (`persistence`), M13 (`/runs/{id}/trace`) over internal URLs read from env (`ORCHESTRATOR_URL`, `PERSISTENCE_URL`, `AGENTOPS_URL`). **No hard-coded `localhost`/IP anywhere in the image** (Tier-3 grep).
* Auth: Argon2/bcrypt hashing (`users.hash`), JWT HS256 from `JWT_SECRET`; `register` enforces unique email; login rate-limited per IP.
* Rate limits (Redis token bucket, harness/04 section 1) -> 429 + `Retry-After`. Input validation with the frozen Pydantic models (422 envelope). Request size cap 64 KiB. CORS closed (same-origin through the Ingress).
* SSE `/runs/{id}/events` relays the orchestrator's event stream with `Last-Event-ID` resume and 15 s heartbeat (U3).
* `/metrics` per harness/04 section 7. HPA target: CPU 70 %, min 2 / max 5 replicas.
* Never calls scouts, M5, M6-M12 or any model directly (negative test #5): only M3 and M2.

## UI (`services/ui`, React + Vite + TypeScript, served by nginx-unprivileged on 3000)
* **API base URL is set at runtime**, not build time: nginx serves `/config.js` generated at container start from env `API_BASE_URL` (default `/api`); the app reads `window.__CONFIG__.apiBase`. No rebuild per environment.
* Screens and the user stories they satisfy: **Profile** (U1: skills, hours/week, weeks, team size, compute, goal, interests; edit); **Discover** (U2: niche box + ranked idea list with verdict chip + one-line reason); **Run view** (U3: running agent, tool calls, spend meter updating from SSE); **Approval modal** (U4: states cost, spent, cap; Approve/Decline); **Validate** (U5: idea text, clarifying-question prompts); **Verdict card** (U6: verdict + stability badge, four gates with details, six score bars each linking to evidence cards with source URL, weights, thresholds, confidence, sensitivity "what flips it", cache badge); **What would make GO** (U7: list of changes with new_score/new_verdict, Apply -> version 2 card); **Challenge** button per claim (U8: shows defended/removed + reason); **History/Compare** (U9: versions list, two-idea six-dimension table); **INSUFFICIENT EVIDENCE card** (U10: states what was missing, no score shown, no guess).
* The UI never renders `BORDERLINE` as a verdict; it is a badge next to the verdict ("GO - BORDERLINE").
* Accessibility: labelled inputs, keyboard-operable modal, colour not the only signal.

## Tests
* Gateway: pytest + httpx against mocked orchestrator/persistence: auth flow, 401/403/422/429 envelopes, SSE resume, no direct calls to non-M3 services.
* UI **component tests** (Vitest + Testing Library; `npm test -- --run`): VerdictCard (all four verdicts, BORDERLINE badge, INSUFFICIENT variant), ApprovalModal, ProfileForm validation, RunProgress with a fake EventSource, WhatIfList, runtime-config loader. CI job `ui-component-tests` runs them when `services/ui/package.json` exists (the Tier-1 evaluator FAILS the project if absent after week 2).

## Done when
U1-U10 "Done when" rows (harness/01) each demonstrable in the UI on the cluster through the Ingress; component tests green; `kubectl get hpa` shows the gateway autoscaler; screenshots list items "the interface (...)" captured.
