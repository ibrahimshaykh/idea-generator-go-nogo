"""M6 core invariants (harness/09 Tests): chunk ids, filters, RRF, rerank, quotes, freshness, competitors, ablation direction."""

import random
import re
from datetime import UTC, datetime
from typing import Any

import pytest
from kb_helpers import NOW, card
from m6.chunking import MAX_WORDS, OVERLAP_WORDS, chunk_card, chunk_text, split_sentences
from m6.embed import HashingEmbedder, cosine, to_dense
from m6.fusion import RRF_K, rrf
from m6.index import QUOTE_MAX, MemoryIndex, best_quote
from m6.rerank import LexicalReranker
from m6.sparse import BM25

WORDS = "alpha beta gamma delta tool users data build fast simple team market growth price plan code report".split()


def _random_text(rng: random.Random, sentences: int) -> str:
    return " ".join(" ".join(rng.choice(WORDS) for _ in range(rng.randint(3, 40))) + "." for _ in range(sentences))


# ------------------------------------------------------------------ chunking: the card id is never lost


def test_chunk_id_property_over_many_random_cards() -> None:
    rng = random.Random(7)
    for n in range(200):
        c = card(n + 1, f"Name{n}", "summary here", text=_random_text(rng, rng.randint(1, 60)))
        chunks = chunk_card(c)
        assert [ch["ord"] for ch in chunks] == list(range(len(chunks)))
        for ch in chunks:
            assert re.fullmatch(r"card_[0-9a-f]+#c\d+", ch["chunk_id"])
            assert ch["chunk_id"].split("#")[0] == c["id"] == ch["card_id"]  # never lose the card id
            assert ch["text"].strip()
        assert all(len(ch["text"].split()) <= MAX_WORDS for ch in chunks[1:])


def test_headline_chunk_is_name_summary_problem() -> None:
    c = card(1, "Remindly", "Invoice reminders")
    c["problem"] = "Late payments hurt"
    assert chunk_card(c)[0]["text"] == "Remindly. Invoice reminders. Late payments hurt."
    assert chunk_card(c)[0]["chunk_id"] == "card_0001#c0"


def test_long_text_is_split_with_overlap_and_no_sentence_is_lost() -> None:
    sentences = [f"Sentence number {i} talks about thing{i} in about ten words or so here." for i in range(80)]
    chunks = chunk_text(" ".join(sentences))
    assert len(chunks) > 3
    joined = " ".join(chunks)
    assert all(s in joined for s in sentences)  # every sentence survives
    first_tail, second_head = chunks[0].split()[-OVERLAP_WORDS:], chunks[1].split()
    assert set(first_tail) & set(second_head)  # consecutive chunks overlap


def test_one_overlong_sentence_is_hard_split() -> None:
    words = " ".join(f"w{i}" for i in range(500))
    assert all(len(c.split()) <= MAX_WORDS for c in chunk_text(words))
    assert split_sentences("") == []


def test_reindexing_a_card_is_idempotent_by_chunk_id(index: MemoryIndex, corpus: list[dict[str, Any]]) -> None:
    chunks_before, version = set(index.chunks), index.version
    index.add_card(corpus[0])
    assert set(index.chunks) == chunks_before and index.version == version + 1
    assert len(index.bm25.docs) == len(index.chunks)


# ------------------------------------------------------------------ fusion and bm25


def test_rrf_scores_and_order() -> None:
    fused = dict(rrf([["a", "b", "c"], ["b", "a", "d"]]))
    assert fused["a"] == pytest.approx(1 / (RRF_K + 1) + 1 / (RRF_K + 2))
    assert fused["b"] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert fused["c"] == pytest.approx(1 / (RRF_K + 3)) and fused["d"] == pytest.approx(1 / (RRF_K + 3))
    assert [d for d, _ in rrf([["x", "y"], ["x"]])][0] == "x"  # in both lists beats in one
    assert len(rrf([[f"d{i}" for i in range(100)]], top=30)) == 30


def test_bm25_finds_the_rare_term_and_respects_the_allow_list() -> None:
    bm = BM25()
    bm.add("d1", "kubernetes dashboard for pods")
    bm.add("d2", "dashboard for budgets")
    assert bm.search("kubernetes")[0][0] == "d1"
    assert bm.search("dashboard", allowed={"d2"}) == [("d2", pytest.approx(bm.search("dashboard", allowed={"d2"})[0][1]))]
    bm.remove("d1")
    assert bm.search("kubernetes") == []


def test_hashing_embedder_is_deterministic_and_unit_length() -> None:
    e = HashingEmbedder()
    a, b = e.embed("invoice reminders for freelancers"), e.embed("invoice reminders for freelancers")
    assert a == b and cosine(a, a) == pytest.approx(1.0) and len(to_dense(a)) == 384
    assert cosine(a, e.embed("kubernetes cluster dashboard")) < 0.2


# ------------------------------------------------------------------ rerank with a fake scorer


class FakeScorer:
    name = "fake"

    def __init__(self, favourite: str) -> None:
        self.favourite = favourite

    def score(self, query: str, candidates: list[dict[str, Any]]) -> list[float]:
        return [10.0 if c["card_name"] == self.favourite else 0.0 for c in candidates]


def test_rerank_order_is_decided_by_the_injected_scorer(corpus: list[dict[str, Any]]) -> None:
    idx = MemoryIndex(reranker=FakeScorer("Budgetly"), clock=lambda: NOW)
    idx.add_cards(corpus)
    top = idx.search("dashboard budget reminders note markdown", k=5)["items"]
    assert top[0]["card_name"] == "Budgetly"
    plain = MemoryIndex(clock=lambda: NOW)
    plain.add_cards(corpus)
    assert plain.search("dashboard budget reminders note markdown", k=5)["items"][0]["card_name"] != "Budgetly"


def test_exact_product_name_query_is_boosted(index: MemoryIndex) -> None:
    assert index.search("Kubeview", k=3)["items"][0]["card_name"] == "Kubeview"
    assert LexicalReranker().score("remindly", [{"text": "x", "card_name": "Remindly"}, {"text": "x", "card_name": "Other"}])[0] > 1.5


# ------------------------------------------------------------------ filters, alone and combined


def ids(result: dict[str, Any]) -> set[str]:
    return {i["card_id"] for i in result["items"]}


def test_filter_by_source(index: MemoryIndex) -> None:
    assert ids(index.search("parking budget tracker kubernetes dashboard monitor", k=20, source=["github"])) == {
        "card_0002",
        "card_0005",
        "card_0004",
    }  # 4 has a github source row
    assert ids(index.search("flashcards", k=20, source=["devto"])) == {"card_0003"}


def test_filter_by_niche(index: MemoryIndex) -> None:
    assert ids(index.search("tracker reminders budget", k=20, niche=["fintech"])) == {"card_0001", "card_0005"}


def test_filter_by_date_uses_published_at_and_falls_back_to_fetched_at(index: MemoryIndex) -> None:
    recent = index.search("invoice flashcards parking note markdown", k=20, date_from="2026-09-01")
    assert ids(recent) == {"card_0001", "card_0004", "card_0006"}
    assert ids(index.search("budget tracker", k=20, date_to="2024-12-31")) == {"card_0005"}
    undated = card(9, "Undated", "no publish date at all for this one", published="", fetched="2026-11-01")
    undated["published_at"] = None
    index.add_card(undated)
    assert "card_0009" in ids(index.search("undated publish date", k=20, date_from="2026-10-01"))


def test_filters_combined(index: MemoryIndex) -> None:
    result = index.search("budget tracker reminders", k=20, niche=["fintech"], source=["github"], date_to="2025-01-01")
    assert ids(result) == {"card_0005"}
    assert index.search("anything", niche=["nonexistent"])["items"] == []


# ------------------------------------------------------------------ quotes, ids, freshness, coverage


def test_every_quote_is_a_verbatim_substring_of_its_chunk_and_short(index: MemoryIndex) -> None:
    for query in ("invoice reminders", "kubernetes pods", "learn a language", "free parking", "markdown notes"):
        for item in index.search(query, k=10)["items"]:
            chunk = index.chunks[item["evidence_id"]]
            assert item["quote"] in chunk["text"] and 0 < len(item["quote"]) <= QUOTE_MAX
            assert item["evidence_id"].split("#")[0] == item["card_id"]


def test_best_quote_truncates_long_sentences_at_a_word_boundary() -> None:
    text = " ".join(["word"] * 200)
    quote = best_quote(text, "word")
    assert len(quote) <= QUOTE_MAX and text.startswith(quote) and not quote.endswith(" ")


def test_response_carries_freshness_and_coverage_for_the_slice(index: MemoryIndex) -> None:
    result = index.search("tracker", k=5, niche=["fintech"])
    assert result["freshness"] == {"newest": "2026-11-30", "oldest": "2026-11-30", "stale": False}
    assert result["coverage"]["niche_cards"] == 2 and result["coverage"]["sources"] == {"github": 1, "hackernews": 1}


def test_stats_staleness_with_a_fake_clock(corpus: list[dict[str, Any]]) -> None:
    clock = {"now": datetime(2026, 12, 1, tzinfo=UTC)}
    idx = MemoryIndex(clock=lambda: clock["now"])
    idx.add_cards(corpus)
    fresh = idx.stats()
    assert (
        fresh["cards"] == 6 and fresh["chunks"] == len(idx.chunks) and fresh["stale_sources"] == ["devto"]
    )  # devto last fetched 2026-10-01
    assert fresh["per_source"]["hackernews"]["newest_fetched_at"] == "2026-11-30"
    clock["now"] = datetime(2026, 12, 20, tzinfo=UTC)  # 20 days later every source is stale
    assert idx.stats()["stale_sources"] == ["devto", "github", "hackernews"]
    assert "fintech" in idx.stats()["niches_below_min"]  # fewer than 15 cards


def test_competitor_existence_rule(index: MemoryIndex) -> None:
    out = index.check_competitors(["Remindly", "kubeview", "Ghostapp"])
    assert out == {"found": {"Remindly": "card_0001", "kubeview": "card_0002"}, "missing": ["Ghostapp"]}
    assert index.find_by_name("") == [] and index.get_card("card_0001")["name"] == "Remindly"


# ------------------------------------------------------------------ ablation direction (recorded numbers live in eval/retrieval)


def test_hybrid_beats_vector_only_on_exact_name_queries() -> None:
    rng = random.Random(3)
    idx = MemoryIndex(clock=lambda: NOW)
    names = [f"Zorbix{n}" for n in range(40)]
    for n, name in enumerate(names, start=1):
        idx.add_card(
            card(
                n,
                name,
                f"{rng.choice(WORDS)} {rng.choice(WORDS)} tool for {rng.choice(WORDS)} users",
                text=_random_text(rng, 4) + f" {name} is the product.",
            )
        )
    hits = {"vector": 0, "hybrid+rerank": 0}
    for n, name in enumerate(names, start=1):
        for mode in hits:
            if f"card_{n:04x}" in {i["card_id"] for i in idx.search(name, k=5, mode=mode)["items"]}:
                hits[mode] += 1
    assert hits["hybrid+rerank"] == 40 and hits["hybrid+rerank"] > hits["vector"]


def test_unknown_mode_is_rejected(index: MemoryIndex) -> None:
    with pytest.raises(ValueError):
        index.search("x", mode="magic")
