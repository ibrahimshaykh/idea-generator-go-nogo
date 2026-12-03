# Production retrieval on the cluster (A3.2)

The `kb` image contains both production models (`bge-small-en-v1.5` and the MiniLM cross-encoder). The cluster **default stays**
`EMBEDDER=hashing`, `RERANKER=lexical`.

## Verified on the cluster (laptop, 5.4 GiB VM)
- With a 1536Mi limit and a 2000m CPU limit, `bge` plus cross-encoder served searches without restarts (about 920Mi used).
- Latency: `bge` plus lexical rerank 1.8-3.7 s; with the cross-encoder 6.5-14 s. Limiting the rerank to 10 candidates or pinning
  onnxruntime to 2 threads did not remove the delay. The cause was not found.
- At that latency the validators time out and every dimension abstains, so the end-to-end run returns `INSUFFICIENT_EVIDENCE`.
  This is why the default was restored. With the default, the end-to-end run returns GO 85.0.
- Search quality of the production models is measured offline: `eval/retrieval/ablation_production.json`.

## Switching to production models
1. In `k8s/kb.yaml` set `EMBEDDER=bge`, `RERANKER=cross-encoder`, limits 2000m / 1536Mi, and apply.
2. Rebuild vectors with `python -m src.reembed` where memory allows. In-pod embedding ran at about 1 chunk per second; embedding the
   exported chunks on the host and upserting them took about 55 minutes.
3. Raise the validators' timeouts, or use a faster machine.

Start-up needs a writable `/tmp` (emptyDir) because the root filesystem is read-only.
