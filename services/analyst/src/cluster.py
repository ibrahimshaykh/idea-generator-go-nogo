"""Deterministic niche clustering (harness/11), pure Python.

Deviation from the spec text: HDBSCAN on UMAP-reduced embeddings needs a heavy numeric stack; this uses spherical k-means on TF-
IDF vectors with a fixed seed, then merges clusters whose centroids are close, and sends clusters smaller than `min_size` (default
15, as specified) to `misc`. Same cards in -> same niches out. `misc` is excluded from trend statistics."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .textvec import SparseVector, Vectorizer, cosine, normalise, surface_forms, tokenize

MISC = "misc"
SEED = 42
MAX_NICHE_SHARE = (
    0.2  # a merge may not create a niche holding more than this share of all cards (stops one generic topic absorbing everything)
)
CENTROID_TERMS = 300


@dataclass
class Niche:
    niche_id: str
    name: str
    members: list[str]
    centroid: SparseVector = field(repr=False, default_factory=dict)
    terms: list[str] = field(default_factory=list)


def _centroid(vectors: list[SparseVector]) -> SparseVector:
    total: dict[str, float] = defaultdict(float)
    for v in vectors:
        for t, w in v.items():
            total[t] += w
    top = dict(sorted(total.items(), key=lambda kv: (-kv[1], kv[0]))[:CENTROID_TERMS])  # keep the centroid short: cosine stays fast
    return normalise(top)


def _init_centers(ids: list[str], vectors: dict[str, SparseVector], k: int, rng: random.Random) -> list[SparseVector]:
    centers = [vectors[ids[rng.randrange(len(ids))]]]
    nearest = {i: cosine(vectors[i], centers[0]) for i in ids}
    while len(centers) < k:
        weights = [max(1e-9, (1.0 - nearest[i]) ** 2) for i in ids]  # k-means++: far-away cards are likelier to become centres
        pick = rng.choices(ids, weights=weights, k=1)[0]
        centers.append(vectors[pick])
        for i in ids:
            nearest[i] = max(nearest[i], cosine(vectors[i], centers[-1]))
    return centers


def kmeans(ids: list[str], vectors: dict[str, SparseVector], k: int, iterations: int = 12) -> dict[int, list[str]]:
    rng = random.Random(SEED)
    centers = _init_centers(ids, vectors, min(k, len(ids)), rng)
    groups: dict[int, list[str]] = {}
    for _ in range(iterations):
        groups = defaultdict(list)
        for i in ids:
            best = max(range(len(centers)), key=lambda c: (cosine(vectors[i], centers[c]), -c))
            groups[best].append(i)
        centers = [_centroid([vectors[i] for i in groups[c]]) if groups.get(c) else centers[c] for c in range(len(centers))]
    return {c: members for c, members in groups.items() if members}


def build_niches(
    cards: list[dict[str, str]], k: int = 48, min_size: int = 15, merge_threshold: float = 0.6, name_terms: int = 3
) -> tuple[list[Niche], list[str]]:
    """Returns (niches, misc_card_ids). Each card needs `id` and `text`; niche ids and names are stable for the same input."""
    cards = sorted(cards, key=lambda c: c["id"])
    vectorizer = Vectorizer([c["text"] for c in cards])
    vectors = {c["id"]: vectorizer.transform(c["text"]) for c in cards}
    ids = [c["id"] for c in cards if vectors[c["id"]]]
    empty = [c["id"] for c in cards if not vectors[c["id"]]]
    if not ids:  # nothing to cluster (an empty KB): no niches, and everything without text is `misc`
        return [], sorted(empty)
    groups = [m for _, m in sorted(kmeans(ids, vectors, k).items())]

    merged = True
    centroids = [_centroid([vectors[i] for i in g]) for g in groups]
    while merged and len(groups) > 1:  # merge the most similar pair while any pair is closer than the threshold
        merged = False
        pairs = sorted(
            ((cosine(centroids[a], centroids[b]), a, b) for a in range(len(groups)) for b in range(a + 1, len(groups))),
            key=lambda t: (-t[0], t[1], t[2]),
        )
        cap = max(MAX_NICHE_SHARE * len(ids), 3 * min_size)  # the share cap needs a floor, or it forbids legitimate niches in small corpora
        best = next((p for p in pairs if p[0] >= merge_threshold and len(groups[p[1]]) + len(groups[p[2]]) <= cap), None)
        if best:
            _, a, b = best
            groups[a] = groups[a] + groups[b]
            centroids[a] = _centroid([vectors[i] for i in groups[a]])
            del groups[b], centroids[b]
            merged = True

    big = [(g, c) for g, c in zip(groups, centroids) if len(g) >= min_size]
    misc = list(empty)
    for g in groups:
        if len(g) < min_size:
            misc.extend(g)  # too small to be a niche: excluded from trends, never invented into one

    texts = {c["id"]: c["text"] for c in cards}
    forms = surface_forms([texts[i] for g, _ in big for i in g])
    doc_terms = {i: set(tokenize(texts[i])) for g, _ in big for i in g}
    global_df: Counter[str] = Counter(t for terms in doc_terms.values() for t in terms)
    total = len(doc_terms)
    niches: list[Niche] = []
    used: set[str] = set()
    for members, centroid in sorted(big, key=lambda gc: (-len(gc[0]), min(gc[0]))):
        in_df: Counter[str] = Counter(t for i in members for t in doc_terms[i])
        # a name term should be common INSIDE the niche and rarer outside it: lift = p_in * log(p_in / p_all)
        scored = sorted(
            (
                (p_in * math.log(p_in / (global_df[t] / total)), t)
                for t, c in in_df.items()
                if (p_in := c / len(members)) >= 0.15 and len(t) > 2
            ),
            key=lambda x: (-x[0], x[1]),
        )
        terms = [t for _, t in scored[:8]] or [t for t in sorted(centroid, key=lambda t: (-centroid[t], t))[:8]]
        words: list[str] = []
        for term in terms:
            word = forms.get(term, term)
            if word not in words:
                words.append(word)
        name_words = words[:name_terms]
        name, spare = " ".join(name_words), iter(words[name_terms:])
        while name in used:  # names are unique: swap in the next distinctive term
            name = " ".join([*name_words[:-1], next(spare, f"{name_words[-1]}{len(used)}")])
        used.add(name)
        niches.append(Niche(niche_id="-".join(name.split()), name=name, members=sorted(members), centroid=centroid, terms=terms))
    return niches, sorted(misc)


def nearest_niches(vector: SparseVector, niches: list[Niche], n: int = 2) -> list[str]:
    ranked = sorted(((cosine(vector, ni.centroid), ni.niche_id) for ni in niches), key=lambda t: (-t[0], t[1]))
    return [niche_id for score, niche_id in ranked[:n] if score > 0]
