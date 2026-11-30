"""Retrieval quality gate (required PR check). OWNER: ibrahim.

Contract (harness/09): eval/retrieval/queries.jsonl holds >= 20 hand-written queries with the card ids that must be retrieved;
eval/retrieval/baseline.json stores the accepted recall_at_5 / mrr; this test runs the retriever over data/snapshot and FAILS
if either metric drops below the baseline. Until M6 exists the gate is SKIPPED -- the Tier-2 evaluator treats a skip as a FAIL.
"""

import json
from pathlib import Path

import pytest

HERE = Path(__file__).parent
QUERIES = HERE / "queries.jsonl"
BASELINE = HERE / "baseline.json"


def _load_queries() -> list[dict]:
    return [json.loads(line) for line in QUERIES.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_gate() -> None:
    if not QUERIES.exists() or not BASELINE.exists():
        pytest.skip("M6 not built yet: queries.jsonl / baseline.json missing (Tier-2 evaluator fails a skipped gate)")
    queries = _load_queries()
    assert len(queries) >= 20, "retrieval quality must be measured on >= 20 hand-written queries"
    from retrieve_runner import evaluate  # eval/retrieval/retrieve_runner.py: Ibrahim implements against services/kb

    got = evaluate(queries)
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert got["recall_at_5"] >= base["recall_at_5"], f"recall@5 {got['recall_at_5']} < baseline {base['recall_at_5']}"
    assert got["mrr"] >= base["mrr"], f"mrr {got['mrr']} < baseline {base['mrr']}"
