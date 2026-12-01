"""M7: niche clustering and naming, trend classification, gap extraction, determinism."""

import math
from datetime import date

import pytest
from a_helpers import TODAY, TOPICS, card, corpus
from m7 import config
from m7.analysis import analyse
from m7.cluster import MISC, build_niches
from m7.gaps import bigrams, complaint_sentences, keywords, mine_gaps
from m7.textvec import Vectorizer, cosine, tokenize
from m7.trends import classify, mann_kendall_p, monthly_series, normalised_slope, percentile, six_month_growth, window


def texts(cards: list[dict]) -> list[dict]:
    return [{"id": c["id"], "text": c["summary"]} for c in cards]


# ------------------------------------------------------------------ clustering and naming


def test_topics_become_named_niches_and_a_tiny_topic_goes_to_misc() -> None:
    cards = corpus()
    niches, misc = build_niches(texts(cards), k=8)
    assert len(niches) == 3 and all(len(n.members) >= config.MIN_NICHE_SIZE for n in niches)
    topic_of = {c["id"]: c["name"].rstrip("0123456789").lower() for c in cards}
    for niche in niches:
        assert len({topic_of[i] for i in niche.members}) == 1  # a niche never mixes topics
    assert {topic_of[i] for n in niches for i in n.members} == {"habit", "kubernetes", "flashcards"}
    assert set(misc) == {c["id"] for c in cards if topic_of[c["id"]] == "tiny"}  # fewer than 15 cards: never invented into a niche


def test_niche_names_are_unique_and_made_of_the_topics_own_words() -> None:
    niches, _ = build_niches(texts(corpus()), k=8)
    names = [n.name for n in niches]
    assert len(set(names)) == len(names) and all(len(n.split()) <= 3 for n in names)
    topic_words = {frozenset(w[:5] for w in words) for words in TOPICS.values() if words[0] != "quantum"}
    for niche in niches:  # every word in a niche name is one of that topic's own words (stemmed)
        stems = {w[:5] for w in niche.name.split()}
        assert any(stems <= {s[:5] for s in tw} | {w[:5] for w in tw} for tw in topic_words) and len(stems) >= 2


def test_same_cards_give_the_same_niches_names_and_members() -> None:
    first, second = build_niches(texts(corpus()), k=8), build_niches(texts(corpus()), k=8)
    assert [(n.niche_id, n.name, n.members) for n in first[0]] == [(n.niche_id, n.name, n.members) for n in second[0]] and first[
        1
    ] == second[1]
    shuffled = list(reversed(corpus()))
    assert [n.name for n in build_niches(texts(shuffled), k=8)[0]] == [n.name for n in first[0]]  # input order does not matter


def test_a_merge_never_creates_one_niche_holding_most_of_the_cards() -> None:
    cards = corpus()[:60]
    niches, _ = build_niches(texts(cards), k=3, merge_threshold=0.0)  # would merge everything if the size cap did not exist
    assert len(niches) >= 2 and max(len(n.members) for n in niches) <= 3 * config.MIN_NICHE_SIZE


def test_vectorizer_ignores_stopwords_and_cosine_is_symmetric() -> None:
    v = Vectorizer(["habit tracker streak", "habit tracker goal", "kubernetes cluster pod"], min_df=2, max_df_ratio=1.0)
    a, b = v.transform("habit tracker"), v.transform("habit streak")
    assert set(a) == {"habit", "tracker"} and math.isclose(cosine(a, b), cosine(b, a)) and 0 < cosine(a, b) < 1
    assert tokenize("The open source app for notes") == ["note"]


# ------------------------------------------------------------------ monthly series


def test_series_has_24_months_with_explicit_zeros_and_excludes_misc() -> None:
    cards = [
        {**card(1, "habit", months_ago=1), "niche": "habit"},
        {**card(2, "habit", months_ago=1, stage="unknown"), "niche": "habit"},
        {**card(3, "tiny"), "niche": MISC},
    ]
    series = monthly_series(cards, TODAY)
    assert list(series) == ["habit"] and len(series["habit"]) == config.WINDOW_MONTHS
    last_month = next(r for r in series["habit"] if r["month"] == "2026-11-01")
    assert last_month == {"month": "2026-11-01", "launches": 1, "mentions": 2}  # two cards mention it, only the launched one is a launch
    assert sum(r["mentions"] for r in series["habit"]) == 2 and series["habit"][0]["mentions"] == 0
    assert window(TODAY)[0] == date(2025, 1, 1) and window(TODAY)[-1] == date(2026, 12, 1)


def test_cards_outside_the_window_or_without_a_date_are_ignored() -> None:
    old = {**card(1, "habit"), "niche": "habit", "published_at": "2019-01-01"}
    undated = {**card(2, "habit"), "niche": "habit", "published_at": None}
    assert monthly_series([old, undated], TODAY) == {}


# ------------------------------------------------------------------ trend classification on synthetic series


def series_of(mentions: list[int], launches: list[int] | None = None) -> list[dict]:
    launches = launches or [0] * len(mentions)
    return [{"month": f"2026-{i % 12 + 1:02d}-01", "launches": launches[i], "mentions": m} for i, m in enumerate(mentions)]


def test_rising_flat_and_saturated() -> None:
    rising = classify(series_of(list(range(1, 25))), size=40, size_p75=100, funded_incumbents=0)
    assert rising["status"] == "rising" and rising["trend_slope"] > config.RISING_SLOPE and rising["p_value"] < config.RISING_P
    flat = classify(series_of([5, 6, 5, 4, 6, 5, 5, 6, 4, 5, 5, 6] * 2), size=40, size_p75=100, funded_incumbents=0)
    assert flat["status"] == "flat"
    big = classify(series_of([9, 8, 9, 8, 9, 8] * 4, launches=[3, 3, 2, 2, 1, 1] * 4), size=300, size_p75=100, funded_incumbents=5)
    assert big["status"] == "saturated" and big["launch_slope"] <= 0
    few_funded = classify(series_of([9, 8, 9, 8] * 6, launches=[3, 3, 2, 2] * 6), size=300, size_p75=100, funded_incumbents=1)
    assert few_funded["status"] == "flat"  # saturation needs at least three funded incumbents


def test_a_noisy_series_without_significance_is_not_rising() -> None:
    wiggle = [5, 9, 3, 8, 4, 9, 2, 8, 5, 9, 3, 8, 4, 10, 2, 8, 5, 9, 3, 9, 4, 8, 3, 9]
    assert classify(series_of(wiggle), size=10, size_p75=100, funded_incumbents=0)["status"] == "flat"


def test_statistics_helpers() -> None:
    assert normalised_slope([1, 2, 3, 4]) == pytest.approx(1 / 2.5) and normalised_slope([0, 0, 0]) == 0.0 and normalised_slope([4]) == 0.0
    assert mann_kendall_p(list(range(12))) < 0.01 and mann_kendall_p([3] * 12) == 1.0 and mann_kendall_p([1, 2]) == 1.0
    assert 0.0 <= mann_kendall_p([1, 3, 2, 5, 4, 7, 6, 9, 8, 11, 10, 12]) <= 1.0
    assert percentile([1, 2, 3, 4], 0.75) == 3.25 and percentile([], 0.5) == 0.0
    assert six_month_growth(series_of([1] * 18 + [3] * 6)) == 0.5 and six_month_growth(series_of([0] * 24)) is None


# ------------------------------------------------------------------ gaps


def test_complaint_mining_and_bigrams() -> None:
    text = "This is fine. Existing trackers are too slow to sync and I hate it. Short."
    assert complaint_sentences(text) == ["Existing trackers are too slow to sync and I hate it."]
    assert ("slow", "sync") in bigrams("Trackers are too slow to sync data")
    kw = keywords("Trackers are too slow to sync and I hate the pricing")
    assert {"tracker", "sync", "price"} <= set(kw) and kw["price"] == "pricing"  # stems map back to readable words
    assert "slow" not in keywords("Trackers are too slow") and "hate" not in keywords("I hate pricing")  # trigger words are not the topic


def test_every_gap_has_at_least_three_evidence_ids_that_exist_in_the_corpus() -> None:
    result = analyse(corpus(), TODAY, k=8)
    assert result["gaps"], "the corpus repeats a complaint in every niche"
    ids = {c["id"] for c in corpus()}
    for gap in result["gaps"]:
        assert gap["kind"] == "complaint" and gap["support"] >= config.MIN_GAP_SUPPORT and len(gap["evidence_ids"]) >= 3
        assert all(e.endswith("#c0") and e.split("#")[0] in ids for e in gap["evidence_ids"])
        assert gap["gap_id"].startswith("gap_") and gap["niche"] in {n["id"] for n in result["niches"]}


def test_gap_ids_are_deterministic_and_weak_complaints_are_dropped() -> None:
    cards = corpus()
    forward = [g["gap_id"] for g in analyse(cards, TODAY, k=8)["gaps"]]
    assert forward == [g["gap_id"] for g in analyse(list(reversed(cards)), TODAY, k=8)["gaps"]]
    labelled = [{**c, "niche": "x", "problem": "I hate how slow syncing is today." if i < 2 else ""} for i, c in enumerate(cards[:10])]
    assert mine_gaps(labelled) == []  # two supporting cards are not enough


# ------------------------------------------------------------------ full pipeline


def test_pipeline_output_shape_and_per_niche_features() -> None:
    result = analyse(corpus(), TODAY, k=8)
    assert len(result["niches"]) == 3 and len(result["misc"]) == 5 and result["computed_for"] == "2026-12-15"
    assert all(tag != [MISC] or card_id in result["misc"] for card_id, tag in result["tags"].items())
    for niche in result["niches"]:
        assert niche["status"] in ("rising", "flat", "saturated") and len(niche["series"]) == config.WINDOW_MONTHS
        keys = {"n_competitors_in_niche", "saturation", "trend_growth", "funding_median_usd"}
        assert set(niche["features"]) == keys and len(niche["top_cards"]) <= 10
        top = niche["top_cards"][0]
        assert result["tags"][top][0] == niche["id"] and len(result["tags"][top]) <= 2
    assert not any(n["id"] == MISC for n in result["niches"])  # misc is excluded from trends


def test_funding_median_comes_from_funded_cards_only() -> None:
    cards = [card(i, "habit", funding=1_000_000 if i < 4 else None) for i in range(20)] + [card(i, "kubernetes") for i in range(20)]
    result = analyse(cards, TODAY, k=4)
    habit = next(n for n in result["niches"] if any(c["name"].startswith("Habit") for c in cards if c["id"] == n["top_cards"][0]))
    assert habit["features"]["funding_median_usd"] == 1_000_000.0
    assert any(n["features"]["funding_median_usd"] == 0.0 for n in result["niches"])
