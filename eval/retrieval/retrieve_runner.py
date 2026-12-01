"""Offline retrieval evaluation (harness/09): loads data/snapshot into the in-memory index (no cluster, no network, no model download) and
measures recall@5, MRR@10 and nDCG@10 on the hand-written queries. `evaluate` is what the CI gate (`test_retrieval_gate.py`) calls.

Usage: python eval/retrieval/retrieve_runner.py [--mode hybrid+rerank] [--ablation]   (--ablation writes eval/retrieval/ablation.json)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "data" / "snapshot"
QUERIES = Path(__file__).parent / "queries.jsonl"
MODES = ("vector", "keyword", "hybrid", "hybrid+rerank")
FIXED_NOW = datetime(2026, 12, 1, tzinfo=UTC)  # a fixed clock keeps the evaluation byte-reproducible
_cache: dict[str, Any] = {}


def load_m6() -> Any:
    """Import services/kb/src as package `m6` (several services have a `src/`, so the name must be unique)."""
    if "m6" not in sys.modules:
        src = ROOT / "services" / "kb" / "src"
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        spec = importlib.util.spec_from_file_location("m6", src / "__init__.py", submodule_search_locations=[str(src)])
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules["m6"] = module
        spec.loader.exec_module(module)
    return sys.modules["m6"]


def build_index(directory: Path = SNAPSHOT, production: bool = False) -> Any:
    """`production=True` uses the deployed models (bge-small embeddings + MiniLM cross-encoder via fastembed); the default needs nothing."""
    key = f"{directory}|{production}"
    if key not in _cache:
        load_m6()
        from m6.embed import BgeEmbedder
        from m6.index import MemoryIndex
        from m6.rerank import CrossEncoderReranker

        embedder, reranker = (BgeEmbedder(), CrossEncoderReranker()) if production else (None, None)
        index = MemoryIndex(embedder, reranker, clock=lambda: FIXED_NOW)
        for line in (directory / "cards.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                data = json.loads(line)
                data.pop("dedupe_key", None)
                index.add_card(data)
        _cache[key] = index
    return _cache[key]


def load_queries(path: Path = QUERIES) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _ndcg(ranked: list[str], relevant: set[str], k: int = 10) -> float:
    dcg = sum(1.0 / math.log2(i + 2) for i, cid in enumerate(ranked[:k]) if cid in relevant)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    return dcg / ideal if ideal else 0.0


def _run_query(index: Any, query: dict[str, Any], mode: str) -> list[str]:
    filters = query.get("filters") or {}
    result = index.search(
        query["query"],
        k=10,
        date_from=filters.get("date_from"),
        date_to=filters.get("date_to"),
        source=filters.get("source"),
        niche=filters.get("niche"),
        mode=mode,
    )
    return [item["card_id"] for item in result["items"]]


def evaluate(queries: list[dict[str, Any]], mode: str = "hybrid+rerank", index: Any = None) -> dict[str, Any]:
    index = index or build_index()
    recalls, rrs, ndcgs = [], [], []
    by_kind: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    for query in queries:
        relevant = set(query["relevant_card_ids"])
        ranked = _run_query(index, query, mode)
        recall = len(relevant & set(ranked[:5])) / min(len(relevant), 5)  # capped: >5 relevant cards cannot all fit in the top 5
        rr = next((1.0 / (i + 1) for i, cid in enumerate(ranked[:10]) if cid in relevant), 0.0)
        ndcg = _ndcg(ranked, relevant)
        recalls.append(recall)
        rrs.append(rr)
        ndcgs.append(ndcg)
        by_kind[query.get("kind", "unknown")].append((recall, rr, ndcg))

    def mean(values: list[float]) -> float:
        return round(sum(values) / len(values), 4) if values else 0.0

    return {
        "mode": mode,
        "n_queries": len(queries),
        "recall_at_5": mean(recalls),
        "mrr": mean(rrs),
        "ndcg_at_10": mean(ndcgs),
        "per_kind": {
            kind: {"n": len(v), "recall_at_5": mean([r for r, _, _ in v]), "mrr": mean([m for _, m, _ in v])}
            for kind, v in sorted(by_kind.items())
        },
    }


def ablation(queries: list[dict[str, Any]], production: bool = False) -> dict[str, Any]:
    index = build_index(production=production)
    return {mode: evaluate(queries, mode, index) for mode in MODES}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="hybrid+rerank", choices=MODES)
    parser.add_argument("--ablation", action="store_true", help="run all four modes and write eval/retrieval/ablation.json")
    parser.add_argument("--production", action="store_true", help="use bge-small + the cross-encoder (needs `pip install fastembed`)")
    parser.add_argument(
        "--write-baseline", action="store_true", help="store the current hybrid+rerank numbers as eval/retrieval/baseline.json"
    )
    args = parser.parse_args()
    queries = load_queries()
    if args.ablation:
        result = ablation(queries, args.production)
        (Path(__file__).parent / ("ablation_production.json" if args.production else "ablation.json")).write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        for mode, row in result.items():
            print(f"{mode:14s} recall@5={row['recall_at_5']:.4f}  mrr={row['mrr']:.4f}  ndcg@10={row['ndcg_at_10']:.4f}")
    else:
        result = evaluate(queries, args.mode)
        print(json.dumps(result, indent=2))
    if args.write_baseline:
        main_row = evaluate(queries, "hybrid+rerank")
        baseline = {
            "recall_at_5": main_row["recall_at_5"],
            "mrr": main_row["mrr"],
            "n_queries": main_row["n_queries"],
            "mode": "hybrid+rerank",
        }
        (Path(__file__).parent / "baseline.json").write_text(
            json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        print("baseline written:", baseline)


if __name__ == "__main__":
    main()
