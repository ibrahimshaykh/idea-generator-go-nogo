"""Keyword side of hybrid search: Okapi BM25 over chunks (in-memory). Postgres mode uses ts_rank_cd(tsv, websearch_to_tsquery) instead."""

from __future__ import annotations

import math
from collections import Counter

from .embed import tokens

K1, B = 1.5, 0.75


class BM25:
    def __init__(self) -> None:
        self.docs: dict[str, Counter[str]] = {}
        self.lengths: dict[str, int] = {}
        self.postings: dict[str, set[str]] = {}
        self._total = 0

    def add(self, doc_id: str, text: str) -> None:
        if doc_id in self.docs:
            self.remove(doc_id)
        terms = Counter(tokens(text))
        self.docs[doc_id] = terms
        self.lengths[doc_id] = sum(terms.values())
        self._total += self.lengths[doc_id]
        for term in terms:
            self.postings.setdefault(term, set()).add(doc_id)

    def remove(self, doc_id: str) -> None:
        terms = self.docs.pop(doc_id, None)
        if terms is None:
            return
        self._total -= self.lengths.pop(doc_id)
        for term in terms:
            self.postings[term].discard(doc_id)

    def search(self, query: str, allowed: set[str] | None = None, limit: int = 50) -> list[tuple[str, float]]:
        n = len(self.docs)
        if not n:
            return []
        avg = self._total / n or 1.0
        scores: dict[str, float] = {}
        for term in set(tokens(query)):
            posting = self.postings.get(term)
            if not posting:
                continue
            idf = math.log(1 + (n - len(posting) + 0.5) / (len(posting) + 0.5))
            for doc_id in posting:
                if allowed is not None and doc_id not in allowed:
                    continue
                tf = self.docs[doc_id][term]
                scores[doc_id] = scores.get(doc_id, 0.0) + idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * self.lengths[doc_id] / avg))
        return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
