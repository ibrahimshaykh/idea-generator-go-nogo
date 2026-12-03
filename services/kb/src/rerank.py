"""Rerank stage (harness/09 step 4). `LexicalReranker` is the deterministic default (query-term coverage + phrase and density bonus + the
exact-product-name boost from the Guide 11.1 recall-at-5 lesson). `CrossEncoderReranker` (ms-marco-MiniLM-L-6-v2) is the production backend,
loaded lazily when RERANKER=cross-encoder. Both implement `score(query, candidates) -> list[float]` so tests can inject a fake scorer.
"""

from __future__ import annotations

import os
import re
from typing import Any, Protocol

from .embed import tokens

NAME_BOOST = 2.0


class Reranker(Protocol):
    name: str

    def score(self, query: str, candidates: list[dict[str, Any]]) -> list[float]: ...


def normalise_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


class LexicalReranker:
    name = "lexical@v1"

    def score(self, query: str, candidates: list[dict[str, Any]]) -> list[float]:
        wanted = set(tokens(query))
        phrase = normalise_name(query)
        out: list[float] = []
        for candidate in candidates:
            text_tokens = tokens(candidate["text"])
            if not wanted or not text_tokens:
                out.append(0.0)
                continue
            coverage = len(wanted & set(text_tokens)) / len(wanted)
            bonus = 0.5 if phrase and phrase in normalise_name(candidate["text"]) else 0.0
            density = len([t for t in text_tokens if t in wanted]) / len(text_tokens)
            score = coverage + bonus + min(density, 0.5)
            name = normalise_name(candidate["card_name"])
            if name and (name == phrase or name in phrase.split() or (len(phrase.split()) <= 3 and name in phrase)):
                score += NAME_BOOST  # exact product-name query: the named card must surface
            out.append(score)
        return out


class CrossEncoderReranker:  # pragma: no cover - needs the optional `fastembed` package and the model files baked into the image
    name = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    def __init__(self) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self._model = TextCrossEncoder("Xenova/ms-marco-MiniLM-L-6-v2", threads=int(os.environ.get("ORT_THREADS", "2")))

    def score(self, query: str, candidates: list[dict[str, Any]]) -> list[float]:
        return [float(s) for s in self._model.rerank(query, [c["text"] for c in candidates], batch_size=8)]
