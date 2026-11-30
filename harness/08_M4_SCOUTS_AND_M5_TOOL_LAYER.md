OWNER: Salman
STATUS: FROZEN
MODULE: M4 Scout agents -- `services/scouts/` (8003); M5 Tool Layer -- `services/tools/` (8004)
SOURCES: Description M4, M5, Figure 1; Guide 5, 9.3, 12

# M4 Scouts and M5 Tool Layer

## M4 must have (verbatim)
Scheduled (CronJob) and on demand, per-source rate limits and failure handling, internet only through M5. **At least 3 sources.**

## M4 design
* Sources (official APIs first, Guide 5): **Hacker News** (Firebase API: `topstories/showstories/askstories`, `item/{id}`), **GitHub** (REST: search repositories/issues by topic, README), **Product Hunt** (official GraphQL API, token) and/or **Reddit** (official OAuth API, token), optional **YC directory** (robots-respecting page fetch). Minimum shipped: HN + GitHub + one of PH/Reddit, on >= 2 distinct platforms.
* Each scout = `fetch via M5 -> parse -> map to IdeaCard -> POST kb /ingest`. Parsing code never touches the network; its only I/O is `POST tools:8004/fetch`. Per-source config in `config/allowlist.yaml` (rate per minute) and per-scout page caps.
* **Failure handling per source:** timeouts, 429 (respect `Retry-After`), 5xx, malformed payload, empty result: log a trace, skip the item, continue the run, record in `ingestion_runs.dropped`; a source that fails entirely marks the run `partial` and never aborts other sources. Circuit breaker: 5 consecutive failures -> pause that source for 30 min.
* Triggers: **CronJob** `scouts-<source>` (`k8s/cronjob-scouts.yaml`: HN every 6 h `0 */6 * * *`, GitHub daily, PH/Reddit daily; `concurrencyPolicy: Forbid`, `restartPolicy: OnFailure`, `backoffLimit: 2`, args `--source hn`) and **on demand** `POST /scout {source, query}` (budget pages counted).
* Cards store `source`, `url`, `fetched_at`; no logins, no private data, only public text (Guide 5). Keys from Secrets (`GITHUB_TOKEN`, `REDDIT_*`, `PRODUCTHUNT_TOKEN`), never committed.

## M5 must have (verbatim)
Connectors, domain allow-list, rate limits, robots.txt, cache, a sanitiser that strips instructions aimed at models, and a NetworkPolicy so only M5 reaches the internet.

## M5 design (`POST /fetch`, harness/04)
Pipeline per request, each step traced: 1 budget check (pages cap) -> 2 **domain allow-list** (`config/allowlist.yaml`, exact host match; else 403 `DOMAIN_NOT_ALLOWED`) -> 3 cache lookup (`v1:fetch:{sha16}`; hit returns `from_cache:true`, costs no page) -> 4 **robots.txt** (fetched once per host, cached 24 h, parsed with `urllib.robotparser`; disallow -> 403; API hosts marked `not_applicable_official_api`) -> 5 **per-domain rate limit** (Redis token bucket, default 30/min; wait <= 5 s else 429) -> 6 connector fetch with clear `User-Agent` from allowlist (`IdeaValidatorBot/1.0 (university course project; ...)`), 10 s timeout, 1 MiB body cap, back-off on 429/5xx -> 7 **sanitiser** -> 8 cache store -> return.
**Sanitiser (injection defence layer 1; layer 2 is M12):** strip HTML/script/style; Unicode-normalise (NFKC) and drop zero-width/bidi-control characters; remove lines/sentences matching instruction-to-model patterns (`ignore (all|previous) instructions`, `you are now`, `system prompt`, `as an AI`, `disregard`, `reveal your`, `[INST]`, `<|im_start|>`, "assistant:" role markers, base64-looking blobs > 200 chars, markdown/HTML comments containing the above); the response lists `sanitiser:{removed:int, rules:[names]}`; every removal increments `blocked_injections_total{rule}` and emits SSE `blocked_injection`. The corpus lives in `eval/behaviour/injection_corpus.jsonl` (>= 20 payloads) and must be 100 % neutralised.
**Connectors:** `hn`, `github`, `producthunt`, `reddit`, `web` (allow-listed pages). Only M5 contains an HTTP client capable of external URLs.

## NetworkPolicy (Guide 9.3; manifests in `k8s/_shared/networkpolicy.yaml`)
Default-deny egress for the namespace; allow DNS (kube-system:53); allow intra-namespace for pods labelled `egress-intra=true`; allow internet (0.0.0.0/0 minus RFC1918/link-local, TCP 80/443) **only for pods labelled `egress-internet=true` (the `tools` Deployment)**; UI pods may reach only `app=gateway:8001`. **CNI must enforce policy: Calico (`minikube start --cni=calico`)**; record the choice and `kubectl get pods -n kube-system -l k8s-app=calico-node` in the report. `scripts/netpol_test.sh` proves: non-M5 pod -> external FAILS; M5 pod -> external WORKS; capture both for the screenshot.

## Tests
Scout parsers with recorded fixtures per source (golden cards); rate-limit/back-off/circuit-breaker with fake clock; failure matrix (timeout, 429, 5xx, malformed, empty); M5: allow-list reject, robots disallow, cache hit, page budget `402`, sanitiser corpus (>= 20 poisoned pages), body cap; static test: no module except `services/tools` imports an HTTP client with a non-env URL; no `localhost` literal.

## Done when
Three sources ingest through M5 on the cluster, NetworkPolicy screenshots captured, injection corpus 100 % neutralised, CronJobs listed by `kubectl get cronjob`.
