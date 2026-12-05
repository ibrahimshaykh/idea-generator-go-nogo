"""An idea typed as plain prose (what the gateway sends) must still be judged for differentiation."""

from m9.features import compute as fx

IDEA = {
    "title": "Offline-first habit tracker",
    "text": "An offline-first habit tracker for students. It records daily routines, reminder alerts, streak history and weekly charts.",
    "core_features": [],
    "customer": "students",
}
CARD = {"id": "card_aaaa", "name": "HabitBox", "summary": "habit tracker for students with daily routines", "problem": "", "text": ""}


def test_prose_idea_gets_a_gap_measure_from_its_sentences() -> None:
    features = fx.differentiation_features(IDEA, [CARD])
    assert features["n_competitors_compared"] == 1
    assert features["gap_coverage"] is not None and features["feature_overlap_max"] is not None


def test_an_idea_with_nothing_stated_still_cannot_be_judged() -> None:
    features = fx.differentiation_features({**IDEA, "text": ""}, [CARD])
    assert features["gap_coverage"] is None


def test_prose_idea_names_the_skills_it_needs() -> None:
    profile = {"skills": ["python"], "interests": [], "goal": "portfolio"}
    assert fx.learning_features(IDEA, profile)["skill_overlap_ratio"] is not None
