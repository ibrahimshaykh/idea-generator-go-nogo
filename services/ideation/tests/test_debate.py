import asyncio

from schemas.models import StudentProfile
from services.ideation.src.debate import Debate, Draft, Gap

PROFILE = StudentProfile(user_id="u_1", hours_per_week=10, weeks_available=10, team_size=1, compute="laptop", goal="portfolio")
GAP = Gap(gap_id="gap_1", niche="student-tools", description="Students need offline export.", evidence_ids=["card_abcd#c0"])


class FixtureDebate(Debate):
    def __init__(self, draft, competitor=None, objections=None):
        super().__init__("http://kb", None, None, None)
        self.draft = draft
        self.competitor = competitor
        self.objections = objections or []
        self.calls = 0

    async def propose(self, profile, gaps, run_id, feedback):
        self.calls += 1
        return [self.draft]

    async def supporting(self, evidence_ids, run_id):
        return [item for item in evidence_ids if item == "card_abcd#c0"]

    async def challenge(self, draft, run_id):
        return self.competitor, self.objections


def run(draft, competitor=None, objections=None):
    async def scenario():
        engine = FixtureDebate(draft, competitor, objections)
        try:
            result = await engine.debate(PROFILE, [GAP], 3, "run_test")
            return result, engine.calls
        finally:
            await engine.close()

    return asyncio.run(scenario())


def draft(**updates):
    return Draft(**{
        "title": "Report Kit", "text": "Offline CSV export for students", "target_user": "students",
        "gap_ids": [GAP.gap_id], "evidence_ids": GAP.evidence_ids, "core_features": ["offline CSV export"],
        "est_effort_hours": 12, **updates,
    })


def test_gap_and_hours_and_clone_constraints():
    positive, _ = run(draft())
    assert len(positive["ideas"]) == 1
    assert run(draft(gap_ids=[]))[0]["ideas"] == []
    assert run(draft(est_effort_hours=91))[0]["dropped"][0]["reason"] == "exceeds available hours"
    clone, _ = run(draft(), ("Existing export app", "card_abcd#c0"))
    assert clone["ideas"] == []
    assert clone["dropped"][0]["defeated_by_evidence_ids"] == ["card_abcd#c0"]


def test_unresolved_objections_are_capped_at_three_rounds():
    result, calls = run(draft(), objections=[{"text": "Clone risk", "evidence_ids": ["card_abcd#c0"]}] * 2)
    assert result["rounds_used"] == calls == 3
    assert not result["ideas"]
    assert result["dropped"][0]["reason"] == "unresolved evidence-backed objections"
