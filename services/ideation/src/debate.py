import json
import math
import os
import re
from collections import Counter
from html import escape
from pathlib import Path
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field, TypeAdapter

from schemas.models import Strict, StudentProfile
from services.kb.src.chunking import chunk_card
from services.orchestrator.src.storage import Store
from services.tools.src.sanitise import sanitise

EVIDENCE = re.compile(r"(card_[0-9a-f]{4,64})#c\d{1,9}$")


class OverBudget(Exception):
    pass


class Gap(BaseModel):
    gap_id: str
    niche: str
    description: str
    evidence_ids: list[str]


class Draft(Strict):
    title: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=3000)
    target_user: str = Field(min_length=1, max_length=120)
    gap_ids: list[str] = Field(max_length=8)
    evidence_ids: list[str] = Field(max_length=20)
    core_features: list[str] = Field(min_length=1, max_length=8)
    est_effort_hours: float = Field(gt=0)


DRAFTS = TypeAdapter(list[Draft])


def similarity(a: str, b: str) -> float:
    left, right = (Counter(re.findall(r"[a-z0-9]{3,}", value.lower())) for value in (a, b))
    norm = math.sqrt(sum(n * n for n in left.values()) * sum(n * n for n in right.values()))
    return sum(n * right[token] for token, n in left.items()) / norm if norm else 0


class Debate:
    def __init__(
        self, kb_url: str, critic_url: str | None, model_url: str | None, budget: tuple[Store, dict[str, int]] | None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.kb = kb_url.rstrip("/")
        self.critic = critic_url.rstrip("/") if critic_url else None
        self.model = model_url.rstrip("/") if model_url else None
        self.budget = budget
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(30, connect=3), trust_env=False, transport=transport)

    async def close(self) -> None:
        await self.client.aclose()

    async def charge(self, run_id: str, **amount: int) -> None:
        if self.budget:
            store, caps = self.budget
            _, exceeded = await store.reserve(run_id, caps, amount)
            if exceeded:
                raise OverBudget(exceeded)

    async def prompt(self, profile: StudentProfile, gaps: list[Gap], run_id: str, feedback: str) -> list[Draft]:
        key = os.environ.get("HOSTED_MODEL_API_KEY")
        headers = {"X-Run-Id": run_id, **({"Authorization": f"Bearer {key}"} if key else {})}
        context = json.dumps({"profile": profile.model_dump(mode="json"), "gaps": [gap.model_dump() for gap in gaps], "feedback": feedback})
        await self.charge(run_id, tokens=math.ceil(len(context) / 4) + 1024)
        prompt = Path("prompts/stream-b/ideation/ideator@v1.md").read_text(encoding="utf-8")
        response = await self.client.post(f"{self.model}/chat/completions", headers=headers, json={
            "model": os.environ["HOSTED_MODEL_NAME"], "max_tokens": 1024, "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": f"<data>{escape(context)}</data>"}],
        })
        response.raise_for_status()
        result = json.loads(response.json()["choices"][0]["message"]["content"])
        return DRAFTS.validate_python(result["ideas"])[:10]

    async def propose(self, profile: StudentProfile, gaps: list[Gap], run_id: str, feedback: str) -> list[Draft]:
        if self.model:
            return await self.prompt(profile, gaps, run_id, feedback)
        return [self.propose_from_gap(gap) for gap in gaps[:5]]

    @staticmethod
    def propose_from_gap(gap: Gap) -> Draft:
        topic = re.search(r"'([^']+)'", gap.description)
        feature = (topic[1] if topic else gap.description).strip(" .")[:70]
        audience = gap.niche.replace("-", " ")[:80]
        return Draft(
            title=f"{feature[:70].capitalize()} workspace",
            text=f"Build a lightweight workflow for {audience} that addresses this reported gap: {gap.description} "
                 "Include an offline-first flow and a verifiable export so students can use it on a laptop.",
            target_user=audience, gap_ids=[gap.gap_id], evidence_ids=gap.evidence_ids,
            core_features=[feature, "offline-first workflow", "verifiable export"], est_effort_hours=18,
        )

    async def supporting(self, evidence_ids: list[str], run_id: str) -> list[str]:
        cards: dict[str, set[str]] = {}
        known = []
        for evidence in evidence_ids:
            match = EVIDENCE.fullmatch(evidence)
            if not match:
                continue
            card_id = match[1]
            if card_id not in cards:
                await self.charge(run_id, steps=1)
                result = await self.client.get(f"{self.kb}/cards/{card_id}", headers={"X-Run-Id": run_id})
                if result.status_code == 404:
                    cards[card_id] = set()
                else:
                    result.raise_for_status()
                    cards[card_id] = {chunk["chunk_id"] for chunk in chunk_card(result.json())}
            if evidence in cards[card_id]:
                known.append(evidence)
        return known

    async def challenge(self, draft: Draft, run_id: str) -> tuple[tuple[str, str] | None, list[dict]]:
        features = " ".join(draft.core_features)
        results = await self.client.post(f"{self.kb}/search", headers={"X-Run-Id": run_id}, json={
            "query": f"{draft.target_user} {features}", "k": 4, "run_id": run_id,
        })
        results.raise_for_status()
        objections = []
        for item in results.json()["items"]:
            response = await self.client.get(f"{self.kb}/cards/{item['card_id']}", headers={"X-Run-Id": run_id})
            if response.status_code == 404:
                continue
            response.raise_for_status()
            card = response.json()
            audience = (card.get("customer") or "").strip().casefold()
            if not audience or similarity(audience, draft.target_user) < 0.9:
                continue
            overlap = max(similarity(features, card.get("text", "")), similarity(features, item["quote"]))
            safe, flags = sanitise(item["quote"])
            if not safe or flags["removed"]:
                continue
            if overlap > .88:
                return (card["name"], item["evidence_id"]), []
            if overlap >= .55:
                objections.append({"text": safe, "evidence_ids": [item["evidence_id"]]})
        if not objections or not self.critic:
            return None, []
        count = min(len(objections), 10)
        claims = [{"claim_id": str(i), **item} for i, item in enumerate(objections[:count])]
        response = await self.client.post(f"{self.critic}/check", json={"run_id": run_id, "claims": claims})
        response.raise_for_status()
        by_id = {row["claim_id"] for row in response.json()["results"] if row["supported"]}
        return None, [item for i, item in enumerate(objections[:count]) if str(i) in by_id]

    async def debate(self, profile: StudentProfile, gaps: list[Gap], max_rounds: int, run_id: str) -> dict:
        vetted = []
        for gap in gaps[:12]:
            content, flags = sanitise(gap.description)
            if content and not flags["removed"] and gap.evidence_ids:
                vetted.append(gap.model_copy(update={"description": content}))
        gap_by_id = {gap.gap_id: gap for gap in vetted}
        surviving: list[dict] = []
        dropped = []
        feedback = ""
        rounds_used = 0
        for round_no in range(1, min(max_rounds, 3) + 1):
            if not vetted:
                break
            rounds_used = round_no
            await self.charge(run_id, steps=1)
            drafts = await self.propose(profile, vetted, run_id, feedback)
            pending = []
            for draft in drafts[:10]:
                await self.charge(run_id, steps=1)
                if any(item["title"] == draft.title for item in surviving):
                    continue
                cited = set(draft.evidence_ids)
                expected = {evidence for gap_id in draft.gap_ids if gap_id in gap_by_id for evidence in gap_by_id[gap_id].evidence_ids}
                reason = ""
                objections: list[str] = []
                if not cited or not expected or not cited <= expected or not set(draft.gap_ids) <= gap_by_id.keys():
                    reason = "missing gap evidence"
                elif draft.est_effort_hours > .9 * profile.available_hours:
                    reason = "exceeds available hours"
                elif len(await self.supporting(draft.evidence_ids, run_id)) != len(cited):
                    reason = "evidence did not resolve in the knowledge base"
                else:
                    await self.charge(run_id, steps=1)
                    clone, challenges = await self.challenge(draft, run_id)
                    if clone:
                        reason = f"Duplicates {clone[0]}"
                        objections = [clone[1]]
                    elif len(challenges) >= 2:
                        reason = "unresolved evidence-backed objections"
                        objections = sorted({e for row in challenges for e in row["evidence_ids"]})
                if reason == "unresolved evidence-backed objections" and round_no < min(max_rounds, 3):
                    pending.append(draft.title)
                elif reason:
                    dropped.append({"title": draft.title, "reason": reason, "defeated_by_evidence_ids": objections})
                else:
                    surviving.append({
                        **draft.model_dump(), "idea_id": f"idea_{uuid4().hex}", "rounds_survived": round_no,
                    })
            if not pending:
                break
            feedback = "Revise these ideas to address the evidence-backed objections: " + ", ".join(pending)
        return {"ideas": surviving[:10], "dropped": dropped, "rounds_used": rounds_used}
