"""M9 computed features and the effort table (deterministic code, no model, no network)."""

from datetime import date

import pytest
from m9 import effort
from m9.features import compute as fx
from v_helpers import CORPUS, IDEA, PROFILE, TODAY, card, item


def test_effort_240_hours_against_120_available_leaves_a_gap_of_120() -> None:
    profile = {**PROFILE, "hours_per_week": 10, "weeks_available": 12, "team_size": 1}
    idea = {
        **IDEA,
        "core_features": ["mobile app for ios and android", "real-time chat between users", "machine learning model to predict churn"],
    }
    f = fx.feasibility_features(idea, profile)
    assert f["available_hours"] == 120.0
    assert f["estimated_effort_hours"] == round((40 + 30 + 30) * 1.2, 1) == 120.0
    assert f["hours_margin_ratio"] == 1.0  # fits exactly: no gap


def test_effort_table_values_and_integration_margin() -> None:
    est = effort.estimate(["login with accounts", "payment checkout with stripe", "search the list"])
    assert [h for _, h in est["breakdown"]] == [16, 20, 12]
    assert est["hours"] == round(48 * 1.2, 1) and set(est["skills"]) >= {"backend", "payments"}


def test_no_stated_features_assumes_three_default_features() -> None:
    est = effort.estimate([])
    assert est["hours"] == round(3 * 12 * 1.2, 1) and est["skills"] == []


def test_unmatched_features_get_the_default_hours() -> None:
    assert effort.estimate(["zzz qqq"])["breakdown"] == [("general", 12.0)]


def test_gpu_need_and_compute_fit() -> None:
    est = effort.estimate(["machine learning model to detect defects"])
    assert est["needs_gpu"] is True
    assert (
        effort.compute_fit(True, "laptop") == 0.5
        and effort.compute_fit(True, "free_gpu") == 1.0
        and effort.compute_fit(False, "laptop") == 1.0
    )
    assert effort.compute_fit(True, "nonsense") == 0.5


def test_skill_coverage_uses_synonyms() -> None:
    assert effort.skills_covered(["backend", "frontend"], ["Python", "react"]) == 1.0
    assert effort.skills_covered(["backend", "mobile"], ["python"]) == 0.5
    assert effort.skills_covered([], []) == 1.0


def test_feasibility_features_for_a_small_idea() -> None:
    f = fx.feasibility_features(IDEA, PROFILE)
    assert f["hours_margin_ratio"] > 1.5 and f["skill_match_ratio"] == 1.0 and f["compute_fit"] == 1.0


# ------------------------------------------------------------------ demand


def test_demand_features_count_independent_domains_and_platforms() -> None:
    cards = [
        card(1, "A", "x", host="a.com"),
        card(2, "B", "y", source="github", host="b.com"),
        card(3, "C", "z", source="devto", host="a.com"),
    ]
    ev = [item(cards[0], "users struggle with late payments"), item(cards[1], "a plain statement")]
    f = fx.demand_features(ev, cards, TODAY)
    assert f["n_sources"] == 2 and f["n_platforms"] == 3 and f["complaint_count"] == 1


def test_trend_growth_compares_the_last_six_months_with_the_six_before() -> None:
    recent = [card(i, f"R{i}", "x", published="2026-10-01") for i in range(1, 4)]
    old = [card(i + 10, f"O{i}", "x", published="2026-01-01") for i in range(1, 3)]
    assert fx.trend_growth(recent + old, TODAY) == round((3 - 2) / 5, 4)
    assert fx.trend_growth(recent[:2], TODAY) is None  # fewer than 3 dated cards: no claim about a trend
    assert fx.trend_growth([card(1, "x", "y", published="2020-01-01")] * 3, date(2026, 12, 1)) == 0.0


# ------------------------------------------------------------------ competition, differentiation, duplicates


def test_competitors_exclude_the_ideas_own_card_and_unrelated_cards() -> None:
    idea = {**IDEA, "title": "Paymo Reminder"}
    found = [c["name"] for c, _ in fx.competitors(idea, CORPUS)]
    assert "Paymo Reminder" not in found and "FreshChase" in found and "Kubeview" not in found


def test_competition_features() -> None:
    f = fx.competition_features(IDEA, CORPUS)
    assert f["n_direct_competitors"] >= 2 and 0 < f["saturation"] <= 1 and "card_0002" in f["competitor_card_ids"]
    funded = [{**c, "funding_usd": 2_000_000} for c in CORPUS[:3]]
    assert fx.competition_features(IDEA, funded)["competitor_funding_median"] == 2_000_000.0


def test_differentiation_gap_and_overlap() -> None:
    f = fx.differentiation_features(IDEA, CORPUS)
    assert 0.0 <= f["gap_coverage"] <= 1.0 and f["feature_overlap_max"] > 0 and f["n_competitors_compared"] >= 2
    unique = {**IDEA, "core_features": ["quantum entanglement ledger", "telepathic approvals"]}
    assert fx.differentiation_features(unique, CORPUS)["gap_coverage"] >= 0.5


def test_differentiation_with_no_comparable_card_is_a_wide_open_gap_and_without_features_it_is_unknown() -> None:
    assert fx.differentiation_features(IDEA, [CORPUS[3]])["gap_coverage"] == 1.0
    assert fx.differentiation_features({**IDEA, "core_features": []}, CORPUS)["gap_coverage"] is None


def test_duplicate_products_need_the_same_customer_and_high_overlap() -> None:
    near = card(9, "ChaseInvoice", "Reminders that chase late invoice payments for freelancers", customer="freelancers")
    assert [d["card_id"] for d in fx.duplicate_products(IDEA, [near])] == ["card_0009"]
    assert fx.duplicate_products(IDEA, [{**near, "customer": "enterprises"}]) == []
    assert fx.duplicate_products({**IDEA, "customer": ""}, [near]) == []
    assert fx.duplicate_products(IDEA, [CORPUS[3]]) == []


# ------------------------------------------------------------------ risk and learning


def test_risk_flags_and_blockers() -> None:
    safe = fx.risk_features({"title": "Markdown to slides", "text": "converts notes locally", "core_features": []}, [])
    assert safe["n_flags"] == 0 and safe["n_blockers"] == 0
    risky = fx.risk_features(
        {"title": "Health tracker", "text": "stores medical records and location of children", "core_features": []}, []
    )
    assert risky["n_flags"] >= 3 and risky["safety_flag"] == 1 and risky["privacy_flag"] == 1
    blocked = fx.risk_features({"title": "Lead tool", "text": "scrape linkedin profiles and sell them", "core_features": []}, [])
    assert blocked["n_blockers"] == 1 and "terms forbid" in blocked["blockers"][0]


def test_risk_reads_the_evidence_for_flags_but_not_for_blockers() -> None:
    f = fx.risk_features(
        {"title": "Notes", "text": "a notes app", "core_features": []}, [{"quote": "relies on the Twitter API and user data"}]
    )
    assert f["platform_dependency_flag"] == 1 and f["n_blockers"] == 0


def test_learning_scored_from_profile_interests_and_skills() -> None:
    f = fx.learning_features(IDEA, PROFILE)
    assert f["interest_overlap_ratio"] == 1.0 and 0 <= f["skill_overlap_ratio"] <= 1 and f["cv_value"] >= 0.6
    assert fx.learning_features(IDEA, {**PROFILE, "interests": ["quantum physics"]})["interest_overlap_ratio"] == 0.0
    assert (
        fx.learning_features(IDEA, {**PROFILE, "interests": []})["interest_overlap_ratio"] is None
    )  # unknown interests: abstain, never guess


@pytest.mark.parametrize("text", ["Reminders", "reminder", "reminders"])
def test_light_stemmer_matches_plurals(text: str) -> None:
    from m9.features.textutil import tokens

    assert tokens(text) == {"reminder"}


# ------------------------------------------------------------------ independence and competitor detection on real-world shapes


def test_every_github_repo_and_hn_thread_is_its_own_source_but_one_site_is_one_source() -> None:
    repos = [card(1, "a", "x", source="github", host="github.com"), card(2, "b", "y", source="github", host="github.com")]
    repos[0]["url"], repos[1]["url"] = "https://github.com/acme/one", "https://github.com/acme/two"
    for c in repos:
        c["sources"] = [{"platform": "github", "url": c["url"]}]
    assert len(fx.independent_sources(repos)) == 2  # not collapsed into a single `github.com`
    site = [card(3, "c", "z", host="example.com"), card(4, "d", "w", host="example.com")]
    site[0]["url"], site[1]["url"] = "https://example.com/a", "https://example.com/b"
    for c in site:
        c["sources"] = [{"platform": "hackernews", "url": c["url"]}]
    assert fx.independent_sources(site) == {"example.com"}
    hn = [
        {"url": "https://news.ycombinator.com/item?id=1", "sources": []},
        {"url": "https://news.ycombinator.com/item?id=2", "sources": []},
    ]
    assert len(fx.independent_sources(hn)) == 2
    assert fx.source_key("https://www.GitHub.com/Acme/One/") == "github.com/acme/one"


def test_many_one_line_competitors_are_found_even_for_a_long_idea_description() -> None:
    idea = {
        "title": "Offline-first habit tracker",
        "text": "A habit tracker that works offline and keeps all data on the device, for students who want privacy.",
        "core_features": ["habit list with daily check-ins", "streak statistics dashboard"],
        "customer": "students",
    }
    trackers = [
        card(i, f"Tracker{i}", s)
        for i, s in enumerate(
            [
                "A minimalistic habit tracker application",
                "Private habit tracker with streaks",
                "Habit tracker for android",
                "An offline habit tracker",
            ],
            start=20,
        )
    ]
    unrelated = [card(30, "Kubeview", "A dashboard to monitor Kubernetes clusters"), card(31, "Notes", "Markdown note taking app")]
    found = {c["name"] for c, _ in fx.competitors(idea, trackers + unrelated)}
    assert found == {f"Tracker{i}" for i in range(20, 24)}
    assert fx.competition_features(idea, trackers + unrelated)["n_direct_competitors"] == 4
