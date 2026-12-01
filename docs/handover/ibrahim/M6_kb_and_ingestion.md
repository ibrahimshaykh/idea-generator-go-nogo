# M6 knowledge base and M6i ingestion: handover (Ibrahim)

**Services/jobs:** `services/kb` (port 8020, `http://kb:8020`), `jobs/ingestion`, `data/snapshot`, `eval/retrieval`, `migrations/versions/kb`. **Specs:** `harness/09`, `harness/10`.

## What is in the cluster right now
- **2,151 cards** (Hacker News Show HN 857, GitHub 898, DEV 396), 7,328 chunks. Postgres holds the authoritative rows; the Qdrant collection `chunks` has the same 7,328 points
  (status green). 14 niches have at least 30 cards; 13 cards are linked across platforms (one card, two `card_sources` rows). No chunk lacks its card id
  (`split_part(chunk_id,'#',1) = card_id` is a table CHECK and was queried: 0 violations).
- **Snapshot** `data/snapshot/cards.jsonl` (6.2 MB) + `MANIFEST.json` rebuilds the whole KB with no network: `python -m jobs.ingestion --source snapshot --kb <url>`.
  It contains cleaned text only: no emails, phone numbers, HTML or keys (scanned before committing).
- **Idempotent:** re-posting 64 cards to the cluster returned `added 0, duplicates 64` and left `kb_index_version` unchanged.

## API (frozen contract `harness/04`)
`POST /search {query, filters?:{date_from,date_to,source[],niche[]}, k?:1..20, run_id}` returns `items` (each an `EvidenceItem` plus `card_name, niche, score, published_at`),
`freshness {newest, oldest, stale}`, `coverage {niche_cards, sources, n_platforms}` and `kb_index_version`. **Use `kb_index_version` in retrieval cache keys.** Quotes are verbatim
substrings of the chunk (at most 280 characters) so M12 can verify them. Also: `GET /cards/{id}`, `GET /cards?name=`, `POST /competitors/check {names}`, `GET /stats`,
`POST /ingest {cards[], source, run_id}` (idempotent), `GET /health`, `GET /ready`. Errors use the `ErrorEnvelope`.

## Retrieval quality (31 hand-labelled queries; `python eval/retrieval/retrieve_runner.py --ablation [--production]`)
Labels were made by pooled judging: the union of the top 10 of all four systems was shown and judged by reading, so no mode is favoured. Recall@5 is capped at `min(|relevant|, 5)`.

| Mode | recall@5 (CI config) | MRR | recall@5 (production models) | MRR |
|---|---|---|---|---|
| vector | 0.660 | 0.701 | 0.794 | 0.887 |
| keyword (BM25) | 0.840 | 0.925 | 0.840 | 0.925 |
| hybrid (RRF) | 0.789 | 0.871 | 0.892 | 0.968 |
| hybrid + rerank | 0.781 | 0.919 | **0.913** | **0.968** |

CI config = signed-hash embeddings + lexical rerank: deterministic, no model download, used by the required `retrieval-gate` (baseline `eval/retrieval/baseline.json`: recall@5 0.7812,
MRR 0.9186). Production models = `bge-small-en-v1.5` (fastembed's quantised ONNX build) + `ms-marco-MiniLM-L-6-v2` cross-encoder. With them every stage improves on the one before,
which is the design working as intended; with the CI config plain keyword search is strongest, an honest result worth quoting in the report.
**The cluster `kb` currently runs the CI config** (`EMBEDDER=hashing`, `RERANKER=lexical`); switching to the production models needs the model files baked into the image
(the pod has no internet) and a re-embed of all chunks, because the two embedding spaces are not interchangeable.

## Decisions and deviations
- Sparse search in Postgres is `ts_rank_cd` over the query's **rarest lexemes** (until about 700 chunks could match), OR-ed, instead of `websearch_to_tsquery` (its implicit AND returns
  nothing for long queries). Ranking every chunk matching a common word took 8.6-15 s; this takes 0.07-0.6 s with the same results.
- Porter stemming (pure Python, validated against the algorithm's published reference pairs) so "automate workflows" matches "workflow automation".
- Independent sources are counted per repo, thread or article on hosting platforms (GitHub, HN, DEV) and per domain elsewhere; counting `github.com` once made ten relevant repos look like one source.
- `kb_0002` adds `cards.source/url/fetched_at/niche_tags` and `kb_meta` (holds `kb_index_version`). Apply with `alembic upgrade heads`; both branch heads (`kb_0002`, `app_0001`) applied cleanly.

## Run and verify
```
pytest services/kb/tests jobs/ingestion/tests eval/retrieval -q --import-mode=importlib   # no cluster needed
python -m jobs.ingestion.audit                                                           # JSON thresholds: >=1500 cards, >=3 sources, >=12 niches with >=30
# cluster (port-forward postgres 15432 and qdrant 16333, set KB_PG_DSN and QDRANT_URL):
pytest services/kb/integration -q --import-mode=importlib                                # parity with the memory backend, filters, idempotency
```

## Not done yet
CronJob `k8s/cronjob-ingestion.yaml` and the drift hook (A3.6), M7 niches (A-10), production models in the cluster, measured resource requests/limits, Product Hunt and Reddit
(no credentials/approval: Reddit blocks anonymous access, so DEV is the third source).
