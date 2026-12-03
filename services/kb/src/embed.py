"""Embedders. `HashingEmbedder` is deterministic, dependency-free and CPU-trivial: signed feature hashing of unigrams and bigrams into 384
dimensions, L2-normalised. It is what CI and the retrieval gate use (no model download, no numpy). `BgeEmbedder`
(BAAI/bge-small-en-v1.5, 384-d) is the production backend and is loaded lazily only when EMBEDDER=bge, so the dependency is optional.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Protocol

from .stem import stem

DIM = 384
TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset(
    "a an and are as at be by for from has have i in is it its of on or that the this to was were will with you your we our".split()
)

SparseVector = dict[int, float]


def raw_words(text: str) -> list[str]:
    """Lower-cased alphanumeric words (no stemming, no stopword removal): what Postgres full-text search gets, since it stems itself."""
    return TOKEN.findall(text.lower())


def tokens(text: str) -> list[str]:
    """Stemmed, stopword-free tokens: the vocabulary of BM25, the reranker and the hashing embedder."""
    return [stem(t) for t in raw_words(text) if t not in STOPWORDS]


class Embedder(Protocol):
    name: str

    def embed(self, text: str) -> SparseVector: ...


def _bucket(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    return value % DIM, 1.0 if (value >> 40) & 1 else -1.0


class HashingEmbedder:
    name = "hashing-384@v1"

    def embed(self, text: str) -> SparseVector:
        words = tokens(text)
        features = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
        vector: SparseVector = {}
        for feature in features:
            index, sign = _bucket(feature)
            vector[index] = vector.get(index, 0.0) + sign * (1.0 if "_" not in feature else 0.7)
        norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
        return {i: v / norm for i, v in vector.items() if v}


def cosine(a: SparseVector, b: SparseVector) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(i, 0.0) for i, v in a.items())


def to_dense(vector: SparseVector) -> list[float]:
    dense = [0.0] * DIM
    for index, value in vector.items():
        dense[index] = value
    return dense


class BgeEmbedder:  # pragma: no cover - needs the optional `fastembed` package and the model files baked into the image
    name = "bge-small-en-v1.5"

    def __init__(self) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding("BAAI/bge-small-en-v1.5", threads=int(os.environ.get("ORT_THREADS", "2")))

    def embed(self, text: str) -> SparseVector:
        vector = next(iter(self._model.embed([text])))
        return {i: float(v) for i, v in enumerate(vector) if v}
