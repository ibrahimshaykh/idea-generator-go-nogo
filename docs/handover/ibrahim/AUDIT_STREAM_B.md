# Audit of Stream B (Tier 2 and Tier 3, harness/26 and 27)

**Status on 2026-12-03: not started.** The audit runs once Stream B module pull requests are merged. Only the setup pull request
"joint: unblock Stream B development" is on `main`; the Stream B services are still the bootstrap stubs (for example `services/tools`
returns `status: stub`). Auditing stubs would only produce "not implemented" for every check, so no issues were opened.

When the modules land, run each check of harness/26 and 27 and record here: check id, file and line, failing assertion, reproduction command.
Open one issue per finding, labelled `stream-b`.
