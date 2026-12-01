"""Retrieval quality gate (required PR check). OWNER: ibrahim.

Contract (harness/09): eval/retrieval/queries.jsonl holds >= 20 hand-written queries with the card ids that must be retrieved;
eval/retrieval/baseline.json stores the accepted recall_at_5 / mrr; this test runs the retriever over data/snapshot and FAILS if either
metric drops below the baseline. It needs no cluster, no network and no model download (hashing embedder + lexical reranker), so it runs
in the plain CI job. Raising the baseline is a deliberate commit: re-run
`python eval/retrieval/retrieve_runner.py --write-baseline` and put the new numbers in the PR description.
"""

import importlib.util
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
QUERIES = HERE / "queries.jsonl"
BASELINE = HERE / "baseline.json"
SNAPSHOT = HERE.parents[1] / "data" / "snapshot"


def _runner():
    spec = importlib.util.spec_from_file_location("retrieve_runner", HERE / "retrieve_runner.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_queries() -> list[dict]:
    return [json.loads(line) for line in QUERIES.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_queries_meet_the_harness_09_minimums() -> None:
    queries = _load_queries()
    kinds = Counter(q["kind"] for q in queries)
    assert len(queries) >= 20, "retrieval quality must be measured on >= 20 hand-written queries"
    assert kinds["exact_name"] >= 5 and kinds["problem"] >= 5
    assert sum(1 for q in queries if q.get("filters")) >= 4, ">= 4 queries must use date/source/niche filters"
    assert all(q["relevant_card_ids"] for q in queries)


def test_every_labelled_card_exists_in_the_snapshot_and_satisfies_its_filters() -> None:
    spec = importlib.util.spec_from_file_location("apply_judgements", HERE / "apply_judgements.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.problems(_load_queries(), module.load_cards()) == []


def test_gate() -> None:
    assert QUERIES.exists() and BASELINE.exists(), "queries.jsonl and baseline.json must be committed (a skipped gate counts as FAIL)"
    assert (SNAPSHOT / "cards.jsonl").exists(), "data/snapshot must be committed"
    queries = _load_queries()
    got = _runner().evaluate(queries)
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert got["recall_at_5"] >= base["recall_at_5"], f"recall@5 {got['recall_at_5']} < baseline {base['recall_at_5']}"
    assert got["mrr"] >= base["mrr"], f"mrr {got['mrr']} < baseline {base['mrr']}"


def test_hybrid_beats_vector_only_on_exact_name_queries() -> None:
    """The Guide 11.1 lesson, measured on the real snapshot: product-name queries are where pure vector search fails."""
    runner = _runner()
    exact = [q for q in _load_queries() if q["kind"] == "exact_name"]
    vector = runner.evaluate(exact, "vector")["recall_at_5"]
    hybrid = runner.evaluate(exact, "hybrid+rerank")["recall_at_5"]
    assert hybrid > vector, f"hybrid {hybrid} should beat vector-only {vector} on exact names"
