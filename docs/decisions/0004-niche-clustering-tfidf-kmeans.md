Title:     Niche clustering: TF-IDF spherical k-means instead of HDBSCAN on UMAP
Status:    Proposed
Context:   The M7 spec names HDBSCAN on UMAP-reduced embeddings. Both need a heavy numeric stack in a small image on a laptop cluster.
Options:   (1) HDBSCAN on UMAP, (2) deterministic spherical k-means on TF-IDF vectors
Decision:  Option 2, fixed seed, size-capped merges, names from terms with the highest lift.
Why:       Same cards give the same niches, names and gap ids, and the image stays small.
Cost:      This deviates from the spec. The number of clusters is chosen by us, and about a quarter of the names are weak.
AI use:    Implementation drafted by AI. Members to record what they verified.
