"""Chunking (harness/09): chunk ids are `{card_id}#c{n}` so a chunk can never lose its card id (Guide 12).

`#c0` is the headline chunk `name. one_liner. problem.`; body chunks `#c1...` are 120-200 words with a 30-word overlap, split on sentence
boundaries (a sentence longer than the maximum is hard-split by words).
"""

from __future__ import annotations

import re
from typing import Any

MIN_WORDS, MAX_WORDS, OVERLAP_WORDS = 120, 200, 30
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def split_sentences(text: str) -> list[str]:
    out: list[str] = []
    for sentence in (s.strip() for s in SENTENCE.split(text)):
        if not sentence:
            continue
        words = sentence.split()
        if len(words) <= MAX_WORDS:
            out.append(sentence)
        else:  # hard split so no chunk can exceed the maximum
            out.extend(" ".join(words[i : i + MAX_WORDS]) for i in range(0, len(words), MAX_WORDS))
    return out


def chunk_text(text: str) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    count = 0
    fresh = False  # does `current` hold sentences that are not already in the previous chunk?
    for sentence in split_sentences(text):
        n = len(sentence.split())
        if current and count + n > MAX_WORDS:
            chunks.append(" ".join(current))
            tail: list[str] = []
            words = 0
            for previous in reversed(current):  # carry the last ~30 words into the next chunk, as whole sentences while they stay short
                size = len(previous.split())
                if words + size > 2 * OVERLAP_WORDS:
                    break
                tail.insert(0, previous)
                words += size
                if words >= OVERLAP_WORDS:
                    break
            if not tail:  # the last sentence is long: carry only its final words
                tail = [" ".join(current[-1].split()[-OVERLAP_WORDS:])]
            current, count, fresh = tail, sum(len(s.split()) for s in tail), False
            if count + n > MAX_WORDS:  # the overlap would push this sentence over the maximum: start clean instead
                current, count = [], 0
        current.append(sentence)
        count += n
        fresh = True
    if current and fresh:
        chunks.append(" ".join(current))
    return chunks


def headline(card: dict[str, Any]) -> str:
    parts = (card["name"], card.get("summary", ""), card.get("problem", ""))
    return ". ".join(part.strip().rstrip(".") for part in parts if part and part.strip()) + "."


def chunk_card(card: dict[str, Any]) -> list[dict[str, Any]]:
    """[{chunk_id, card_id, ord, text, date}] for one card; ord 0 is the headline chunk."""
    card_id = card["id"]
    when = card.get("published_at") or card.get("fetched_at")
    texts = [headline(card), *chunk_text(card.get("text", ""))]
    return [{"chunk_id": f"{card_id}#c{n}", "card_id": card_id, "ord": n, "text": text, "date": when} for n, text in enumerate(texts)]
