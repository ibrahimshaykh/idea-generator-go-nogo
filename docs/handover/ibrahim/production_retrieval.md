# Production retrieval on the cluster (A3.2): attempted, rolled back

Measured offline with the production models (`eval/retrieval/ablation_production.json`). The cluster still runs the CI setup (`EMBEDDER=hashing`, `RERANKER=lexical`).

## What was tried (laptop cluster, 5.4 GiB VM)
- An image with both models baked in built and started (929 MB). It needed a `/tmp` emptyDir (read-only root filesystem) and `chmod -R a+rX` on the model directory.
- The pod was OOM-killed at a 1 GiB limit, once at start-up and again on the first search.
- Re-embedding 7,328 chunks did not finish: about 1 chunk per second inside the pod, and 512 chunks in about 20 minutes from the host.

The deployment was rolled back and the 7,328 vectors were restored. The end-to-end run passed afterwards.

## What would make it work
A machine with more free memory, a rerank batch size of 8 (to cap peak memory), a limit of about 1.5 GiB, and batched re-embedding.
