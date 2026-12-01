"""TF-IDF text vectors in pure Python: tokenising with a light stemmer, cosine similarity and readable names for clusters of cards."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence

from .stem import stem

WORD = re.compile(r"[a-z][a-z0-9]+")
STOP = frozenset(
    (
        "a an and are as at be by for from has have in is it its of on or that the this to was were will with you your we our "
        "can not no but if so do does did how what when which who why all any more most other some such than then there these "
        "they their them into out up about also just only very one two use used using uses make made new open source free simple "
        "easy fast based built build app tool tools web platform project system software application apps like get set run runs "
        "running want need needs help helps create created show hn work time alternative modern quite spent happy written record "
        "style way thing things lot really still even much many first year years day days week weeks month months today "
        "something someone anyone everyone people user users github com http https www every problem actually been few wanted "
        "now yet right site lol little best side shows hacker feedback fun take taking come came back know think thought tried "
        "try trying going went got getting found find finding looking look looked idea ideas try seems seem etc hello hi thanks "
        "thank please maybe probably pretty bit able works worked working great good better awesome cool nice"
    ).split()
)

SparseVector = dict[str, float]


def tokenize(text: str) -> list[str]:
    return [stem(w) for w in WORD.findall(text.lower()) if w not in STOP and len(w) > 2]


def surface_forms(texts: Sequence[str]) -> dict[str, str]:
    """stem -> the most frequent original word, so a cluster can be named with real words instead of stems."""
    counts: dict[str, Counter[str]] = {}
    for text in texts:
        for word in WORD.findall(text.lower()):
            if word not in STOP and len(word) > 2:
                counts.setdefault(stem(word), Counter())[word] += 1
    return {s: c.most_common(1)[0][0] for s, c in counts.items()}


def normalise(vector: SparseVector) -> SparseVector:
    norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
    return {t: v / norm for t, v in vector.items()}


def cosine(a: SparseVector, b: SparseVector) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())


class Vectorizer:
    """Fits document frequencies once; terms that are too rare (noise) or too common (no signal) are ignored."""

    def __init__(self, documents: Sequence[str], min_df: int = 2, max_df_ratio: float = 0.4) -> None:
        tokenised = [tokenize(d) for d in documents]
        df: Counter[str] = Counter(t for toks in tokenised for t in set(toks))
        n = len(documents)
        self.idf = {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items() if c >= min_df and c <= max_df_ratio * n}

    def transform(self, text: str) -> SparseVector:
        counts = Counter(t for t in tokenize(text) if t in self.idf)
        return normalise({t: (1 + math.log(c)) * self.idf[t] for t, c in counts.items()})


def top_terms(centroid: SparseVector, k: int = 5) -> list[str]:
    return [t for t, _ in sorted(centroid.items(), key=lambda kv: (-kv[1], kv[0]))[:k]]
