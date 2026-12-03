# Report sections: Intelligence and Decision Core (draft for the joint report)

## Knowledge base and ingestion
The knowledge base holds 2,151 cards and 7,328 chunks from three sources: Hacker News (857), GitHub (898) and DEV (396). Postgres is authoritative and Qdrant holds the vectors. Ingestion is idempotent and runs daily as a CronJob.

## Retrieval
Search fuses dense and keyword results with reciprocal rank fusion and then reranks. On 31 hand-written queries the production models reach recall@5 0.89 to 0.91 (see `eval/retrieval/ablation_production.json`). The deployed offline setup reaches 0.78 recall@5 and 0.92 MRR. The production models run on the cluster but take 6 to 14 s per search on the laptop, so the offline setup stays the default.

## Niche analysis
45 named niches plus `misc`, with monthly series and a gap list that cites evidence. All niches classify as flat, because the snapshot over-samples old months. We use TF-IDF k-means instead of HDBSCAN.

## Validation and verdict
Four scorers run in parallel. Each score cites evidence or abstains. The verdict engine is deterministic code with no model call: gates, weighted score, confidence, floor and 14 sensitivity runs. It reproduces the golden values 70.5, 69.87, 73.5 and 73.07.

## Scoring model and fine-tuning
The deployed scorer is a rule baseline. The dataset has 2,319 examples split by idea, with no overlap with the labelled set. No model has been trained and no example has been hand-checked yet.

## Resources and reliability
Under a sequential load, 39 of 39 end-to-end runs passed. Default 1 s probe timeouts caused crash loops after cluster restarts; startup probes and longer timeouts fixed them.

## Limitations
The rule baseline is crude. About a quarter of the niche names are weak. Load was not tested with concurrent users.
