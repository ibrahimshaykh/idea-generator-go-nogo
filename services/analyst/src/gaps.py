"""Gap list (harness/11): recurring complaints per niche, each backed by evidence ids that exist in the KB.

A card's `problem` field holds the complaint-bearing sentences found at ingestion, and the KB's headline chunk `card_x#c0` always
contains it, so `card_x#c0` is a real, citable evidence id. Complaints are grouped per niche by their most frequent stemmed word
pair; a group needs at least 3 distinct supporting cards or it is dropped. Ids are a hash of (niche, phrase), so the same cards
produce the same gaps. M8 must cite `gap_id`s; M9 reads the list as a feature. Feature-matrix holes (kind `missing_feature`) need
competitor feature lists and are not mined yet."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import Any

from . import config
from .stem import stem
from .textvec import STOP, WORD

SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def complaint_sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.split(text) if len(s.strip()) > 20 and any(p in s.lower() for p in config.COMPLAINT_PATTERNS)]


def bigrams(sentence: str) -> set[tuple[str, str]]:
    words = [w for w in WORD.findall(sentence.lower()) if w not in STOP and len(w) > 2]
    stems = [stem(w) for w in words]
    return {(a, b) for a, b in zip(stems, stems[1:]) if a != b}


PATTERN_STEMS = frozenset(stem(w) for p in config.COMPLAINT_PATTERNS for w in WORD.findall(p.lower()))
GENERIC = frozenset(
    stem(w)
    for w in (
        "because code copy develop developer build create project github tool thing things need problem issue issues feature features "
        "make work works working time people really actually often sometimes still also even much many most more other another every "
        "every each such like want wanted just only able available using used uses made makes lets let help helps provide provides "
        "always never over under after before while during control engine engineer generated"
    ).split()
)


def keywords(sentence: str) -> dict[str, str]:
    """stem -> readable word for the topic words of a complaint.

    Trigger words ("slow", "missing", "hate") and generic filler are excluded, so a gap names WHAT is slow or missing.
    """
    out: dict[str, str] = {}
    for word in WORD.findall(sentence.lower()):
        if word in STOP or len(word) <= 3:
            continue
        s = stem(word)
        if s not in PATTERN_STEMS and s not in GENERIC:
            out.setdefault(s, word)
    return out


def mine_gaps(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """cards need `id`, `niche`, `problem`. Returns gaps sorted by (niche, -support, gap_id)."""
    per_niche: dict[str, dict[str, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))
    surface: dict[tuple[str, str], str] = {}
    for card in sorted(cards, key=lambda c: c["id"]):
        niche = card.get("niche")
        if not niche or niche == "misc":
            continue
        for sentence in complaint_sentences(card.get("problem", "")):
            for topic, word in keywords(sentence).items():
                per_niche[niche][topic].setdefault(card["id"], sentence)
                surface.setdefault((niche, topic), word)
    gaps = []
    for niche, pairs in per_niche.items():
        taken: set[str] = set()
        for topic, supporters in sorted(pairs.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            ids = sorted(supporters)
            if len(ids) < config.MIN_GAP_SUPPORT or set(ids) <= taken:
                continue  # too little support, or the same cards already explain a stronger gap
            taken.update(ids)
            phrase = surface[(niche, topic)]
            example = supporters[ids[0]]
            gaps.append(
                {
                    "gap_id": "gap_" + hashlib.sha1(f"{niche}|{phrase}".encode()).hexdigest()[:10],  # noqa: S324 (an identifier, not a secret)
                    "niche": niche,
                    "description": f"Recurring complaint about '{phrase}': {example[:160]}",
                    "kind": "complaint",
                    "evidence_ids": [f"{card_id}#c0" for card_id in ids[: config.MAX_GAP_EVIDENCE]],
                    "support": len(ids),
                }
            )
            if sum(1 for g in gaps if g["niche"] == niche) >= 5:
                break
    return sorted(gaps, key=lambda g: (g["niche"], -g["support"], g["gap_id"]))
