# ui -- M1 Web UI

- **Module id:** M1
- **Owner:** Salman
- **Port:** 3000 (docs/PORT_MAP.md)
- **DNS:** `http://ui:3000` / `ui.idea-validator.svc.cluster.local` (docs/SERVICE_DNS.md)
- **Purpose:** chat, live progress, verdict card, approvals, history
- **Spec:** see the matching file in `harness/`.
- **Layout:** `src/` (app), `tests/`, `requirements.txt` (pinned, owned here), `Dockerfile` (build context = repo root).

Run `npm ci`, `npm test -- --run`, and `npm run build` with Node 20. For local development set `GATEWAY_URL` to your running gateway before `npm run dev`; Vite proxies `/api` through the same origin.

The deployment serves React on port 3000 and emits `/config.js` using `API_BASE_URL` at startup. The browser sends its JWT only to the gateway through the configured same-origin path. Live progress reconnects with the last received event ID and checks run status periodically.
