"""M9 agents: parallelism, the evidence rule, abstention paths, the competitor-existence rule, gate inputs and the HTTP contract."""

import asyncio
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from m9.agents import DIMENSIONS, post_validate, validate_idea
from m9.clients import UpstreamError
from m9.main import create_app, load_rubric_versions
from v_helpers import CORPUS, IDEA, PROFILE, FakeKB, RulesScorer, ScriptedScorer, card, deps, item

from schemas.models import DimensionScore

ROOT = Path(__file__).resolve().parents[3]


def run(kb: Any = None, scorer: Any = None, idea: dict | None = None, profile: dict | None = None, **kw: Any) -> dict[str, Any]:
    d = deps(kb or FakeKB(CORPUS), scorer or RulesScorer(), **kw)
    return asyncio.run(validate_idea(d, idea or IDEA, profile or PROFILE, "run1"))


def by_dim(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["dimension"]: s for s in result["scores"]}


# ------------------------------------------------------------------ happy path with the real M10 rules


def test_six_scores_with_real_evidence_ids_in_canonical_order() -> None:
    result = run()
    assert [s["dimension"] for s in result["scores"]] == list(DIMENSIONS)
    scores = by_dim(result)
    retrieved = {f"card_{i:04x}#c0" for i in range(1, 5)}
    for s in result["scores"]:
        DimensionScore.model_validate(s)  # satisfies the frozen contract
        assert s["rubric_version"] == f"{s['dimension']}@v1"
        if not s["abstained"]:
            assert s["evidence_ids"] and set(s["evidence_ids"]) <= retrieved
    assert scores["demand_pain"]["abstained"] is False and scores["feasibility"]["score"] is not None
    assert set(result["features"]) == set(DIMENSIONS)


def test_gate_inputs_for_m11() -> None:
    gate = run()["gate_inputs"]
    assert gate["n_sources"] == 4 and gate["n_platforms"] == 3 and gate["estimated_effort_hours"] > 0
    assert gate["risk_blockers"] == []
    assert gate["duplicate_products"] == [] or all(set(d) == {"name", "card_id"} for d in gate["duplicate_products"])


def test_blockers_and_duplicates_reach_the_gate_inputs() -> None:
    risky = {**IDEA, "text": "scrape linkedin profiles for freelancers"}
    assert run(idea=risky)["gate_inputs"]["risk_blockers"] == ["scraping a site whose terms forbid it"]
    near = card(9, "ChaseInvoice", "Reminders that chase late invoice payments for freelancers", customer="freelancers")
    gate = run(kb=FakeKB([near, *CORPUS]))["gate_inputs"]
    assert {"name": "ChaseInvoice", "card_id": "card_0009"} in gate["duplicate_products"]


# ------------------------------------------------------------------ parallel, timeouts, failures


def test_the_four_scorers_overlap_in_time() -> None:
    scorer = RulesScorer(delay=0.2)
    started = time.perf_counter()
    run(scorer=scorer)
    elapsed = time.perf_counter() - started
    assert scorer.max_active >= 4  # S1, S2, S3 and S4 were in flight together
    assert elapsed < 6 * 0.2 * 0.75  # six scorer calls would take 1.2 s in sequence


def test_a_slow_scorer_times_out_and_abstains_only_its_own_dimensions() -> None:
    class SlowRisk(RulesScorer):
        async def score(self, payload: dict[str, Any]) -> dict[str, Any]:
            if payload["rubric"].startswith("risk"):
                await asyncio.sleep(1.0)
            return await super().score(payload)

    scores = by_dim(run(scorer=SlowRisk(), timeout=0.2))
    assert scores["risk"]["abstained"] is True and "timed out" in scores["risk"]["reason"]
    assert all(not scores[d]["abstained"] for d in ("demand_pain", "competition", "feasibility"))


def test_kb_failure_abstains_every_scorer_instead_of_crashing() -> None:
    kb = FakeKB(CORPUS)
    kb.fail = True
    result = run(kb=kb)
    assert all(s["abstained"] for s in result["scores"]) and len(result["scores"]) == 6
    assert all("kb /search failed" in s["reason"] or "kb down" in s["reason"] for s in result["scores"])


def test_empty_evidence_abstains_every_dimension() -> None:
    assert all(s["abstained"] for s in run(kb=FakeKB([])).get("scores", []))


def test_scorer_upstream_error_abstains_that_dimension() -> None:
    scorer = ScriptedScorer(UpstreamError("scorer down"))
    assert all(s["abstained"] for s in run(scorer=scorer)["scores"])


# ------------------------------------------------------------------ post-validation: fabricated ids, sanity, retry once


GOOD = {"score": 3.0, "confidence": 0.7, "evidence_ids": ["card_0001#c0"], "reason": "ok", "abstained": False, "model": "m"}


def test_fabricated_evidence_id_is_rejected_retried_once_then_abstained() -> None:
    scorer = ScriptedScorer({**GOOD, "evidence_ids": ["card_dead#c9"]})
    scores = by_dim(run(scorer=scorer))
    assert scores["demand_pain"]["abstained"] is True and "fabricated_evidence_id" in scores["demand_pain"]["reason"]
    assert scorer.calls == 12  # six dimensions x (first try + one retry)


def test_a_valid_answer_on_the_retry_is_accepted() -> None:
    bad, good = {**GOOD, "evidence_ids": ["card_dead#c9"]}, GOOD
    scorer = ScriptedScorer(bad, good, bad, good, bad, good, bad, good, bad, good, bad, good)
    assert all(not s["abstained"] for s in run(scorer=scorer)["scores"])


@pytest.mark.parametrize(
    ("dimension", "features", "score"),
    [
        ("demand_pain", {"n_sources": 0}, 4.0),
        ("competition", {"n_direct_competitors": 9}, 5.0),
        ("feasibility", {"hours_margin_ratio": 0.2}, 4.0),
        ("risk", {"n_blockers": 1}, 4.0),
        ("differentiation", {"feature_overlap_max": 0.99}, 3.5),
    ],
)
def test_scores_that_contradict_the_computed_features_are_rejected(dimension: str, features: dict, score: float) -> None:
    answer = {**GOOD, "score": score}
    assert post_validate(dimension, answer, {"card_0001#c0"}, features) == "score_contradicts_features"
    assert post_validate(dimension, {**answer, "score": 0.0}, {"card_0001#c0"}, features) is None


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ({**GOOD, "score": 6}, "score_out_of_range"),
        ({**GOOD, "score": None}, "score_out_of_range"),
        ({**GOOD, "confidence": 1.5}, "confidence_out_of_range"),
        ({**GOOD, "evidence_ids": []}, "no_evidence_ids"),
        ({**GOOD, "evidence_ids": ["card_ffff#c0"]}, "fabricated_evidence_id"),
    ],
)
def test_post_validate_rejections(answer: dict, error: str) -> None:
    assert post_validate("demand_pain", answer, {"card_0001#c0"}, {}) == error


def test_an_abstaining_scorer_is_passed_through() -> None:
    assert post_validate("risk", {"abstained": True, "score": None}, set(), {}) is None


# ------------------------------------------------------------------ competitor-existence rule


def test_a_competitor_that_is_not_a_kb_card_is_stripped_and_costs_confidence() -> None:
    idea = {**IDEA, "named_competitors": ["Ghostapp", "FreshChase"]}
    answer = {**GOOD, "evidence_ids": ["card_0001#c0"], "reason": "Ghostapp already does this", "score": 3.0, "confidence": 0.7}
    scorer = ScriptedScorer(answer)
    scores = by_dim(run(kb=FakeKB(CORPUS, missing={"Ghostapp"}), scorer=scorer, idea=idea))
    for dim in ("competition", "differentiation"):
        DimensionScore.model_validate(scores[dim])  # the stripped-competitor answer must still satisfy the frozen contract
        assert "Ghostapp" not in scores[dim]["reason"] and "[unverified competitor removed]" in scores[dim]["reason"]
        assert scores[dim]["confidence"] == 0.5 and scores[dim]["features"]["unverified_competitors"] == "Ghostapp"
    assert scores["demand_pain"]["confidence"] == 0.7  # other dimensions are untouched


def test_all_named_competitors_existing_changes_nothing() -> None:
    idea = {**IDEA, "named_competitors": ["FreshChase"]}
    assert by_dim(run(kb=FakeKB(CORPUS), scorer=ScriptedScorer(GOOD), idea=idea))["competition"]["confidence"] == 0.7


# ------------------------------------------------------------------ learning from the profile; evidence reuse; one dimension


def test_learning_reflects_the_students_interests() -> None:
    keen = by_dim(run())["learning"]
    bored = by_dim(run(profile={**PROFILE, "interests": ["quantum physics"]}))["learning"]
    assert keen["score"] > bored["score"]
    # rubric learning@v1 abstains only when neither skills nor interests can be cited
    assert by_dim(run(profile={**PROFILE, "interests": []}))["learning"]["abstained"] is False


def test_preset_evidence_skips_the_kb_search() -> None:
    kb = FakeKB(CORPUS)
    ev = [item(CORPUS[0], "Late payments hurt freelancers"), item(CORPUS[1])]
    d = deps(kb, RulesScorer())
    asyncio.run(validate_idea(d, IDEA, PROFILE, "r", evidence=ev))
    assert kb.searches == [] and kb.card_fetches == 2  # cards are fetched once each, shared by all four scorers


def test_score_one_reruns_a_single_dimension() -> None:
    result = asyncio.run(validate_idea(deps(FakeKB(CORPUS), RulesScorer()), IDEA, PROFILE, "r", only="feasibility"))
    assert [s["dimension"] for s in result["scores"]] == ["feasibility"]


# ------------------------------------------------------------------ HTTP


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app(deps(FakeKB(CORPUS), RulesScorer())))


def body(**over: Any) -> dict[str, Any]:
    return {"idea": IDEA, "profile": PROFILE, "run_id": "r1", **over}


def test_validate_idea_endpoint(client: TestClient) -> None:
    out = client.post("/validate-idea", json=body()).json()
    assert len(out["scores"]) == 6 and {"n_sources", "n_platforms", "estimated_effort_hours", "risk_blockers", "duplicate_products"} <= set(
        out["gate_inputs"]
    )
    assert client.post("/score-one", json=body(dimension="risk")).json()["scores"][0]["dimension"] == "risk"


@pytest.mark.parametrize(
    "bad",
    [
        {"idea": {"title": ""}},
        {"profile": {**PROFILE, "goal": "world_domination"}},
        {"dimension": "vibes"},
        {"extra": 1},
        {"idea": {**IDEA, "rogue": 1}},
    ],
)
def test_invalid_requests_use_the_error_envelope(client: TestClient, bad: dict) -> None:
    path = "/score-one" if "dimension" in bad else "/validate-idea"
    r = client.post(path, json=body(**bad))
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_probes(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok", "service": "validators"}
    assert client.get("/ready").json()["ready"] is True


def test_rubric_versions_come_from_the_registry_file() -> None:
    versions = load_rubric_versions(ROOT / "config" / "rubric_versions.yaml")
    assert versions == {d: 1 for d in DIMENSIONS}
    with pytest.raises(ValueError):
        import tempfile

        path = Path(tempfile.mkdtemp()) / "r.yaml"
        path.write_text("rubric_set: r1\ndimensions: {risk: 1}\n", encoding="utf-8")
        load_rubric_versions(path)


def test_the_service_never_returns_a_verdict(client: TestClient) -> None:
    assert "verdict" not in client.post("/validate-idea", json=body()).text.lower()


def test_demand_evidence_is_drawn_from_every_platform_so_independence_can_be_observed() -> None:
    kb = FakeKB(CORPUS)
    asyncio.run(validate_idea(deps(kb, RulesScorer()), IDEA, PROFILE, "r"))
    per_platform = [q for q in kb.searches if "|" in q.split(" ")[-1]]
    assert {q.split("|")[-1] for q in per_platform} == {"hackernews", "github", "devto"}
    result = run()
    assert result["gate_inputs"]["n_platforms"] == 3  # hackernews + github + devto cards all reached the gate inputs


def test_the_competition_scorer_asks_for_twenty_results() -> None:
    class Spy(FakeKB):
        sizes: list[int] = []

        async def search(self, query: str, k: int, run_id: str, filters: dict | None = None) -> list[dict]:
            self.sizes.append(k)
            return await super().search(query, k, run_id, filters)

    kb = Spy(CORPUS)
    asyncio.run(validate_idea(deps(kb, RulesScorer()), IDEA, PROFILE, "r"))
    assert 20 in kb.sizes
