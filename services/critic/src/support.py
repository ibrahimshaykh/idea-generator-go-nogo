import asyncio
import os
import re
from html import escape
from pathlib import Path

import httpx
from pydantic import Field

from schemas.models import Strict
from services.kb.src.chunking import chunk_card

from .rails import content_rail

EVIDENCE = re.compile(r"(card_[0-9a-f]{4,64})#c([0-9]{1,9})$")
WORDS = re.compile(r"\b[a-z][a-z0-9-]{2,}\b")
NUMBERS = re.compile(r"\b\d+(?:\.\d+)?\b")
STOP = {"the", "and", "with", "for", "are", "that", "this", "was", "have", "has", "from", "can", "will", "does", "app", "tool"}


class Claim(Strict):
    claim_id: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=4000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=16)
    named_competitors: list[str] = Field(default_factory=list, max_length=10)


class Entailment(Strict):
    supported: bool
    reason: str = Field(max_length=500)


def lexical_support(claim: str, quotes: list[str]) -> bool:
    text = " ".join(quotes).lower()
    indicators = set(WORDS.findall(claim.lower())) - STOP
    claim_names = {word.lower() for word in re.findall(r"(?<![.!?]\s)(?<=\s)\b[A-Z][a-zA-Z0-9-]{2,}\b", claim)}
    return bool(
        indicators and len(indicators & set(WORDS.findall(text))) / len(indicators) >= 0.65
        and set(NUMBERS.findall(claim)).issubset(NUMBERS.findall(text))
        and all(name in text for name in claim_names)
    )


class Critic:
    def __init__(self, kb_url: str, entail_url: str | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self.kb = kb_url.rstrip("/")
        self.entail_url = entail_url
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(8, connect=3), trust_env=False, transport=transport)

    async def close(self) -> None:
        await self.client.aclose()

    async def card(self, card_id: str, run_id: str):
        response = await self.client.get(f"{self.kb}/cards/{card_id}", headers={"X-Run-Id": run_id})
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        payload = response.json()
        return {chunk["chunk_id"]: chunk["text"] for chunk in chunk_card(payload)}

    async def check(self, claims: list[Claim], run_id: str) -> list[dict]:
        card_ids = sorted({match[1] for claim in claims for evidence in claim.evidence_ids if (match := EVIDENCE.fullmatch(evidence))})
        slots = asyncio.Semaphore(6)

        async def bounded(card_id: str) -> dict:
            async with slots:
                return await self.card(card_id, run_id)

        chunks = {}
        for result in await asyncio.gather(*(bounded(card_id) for card_id in card_ids), return_exceptions=True):
            if isinstance(result, BaseException):
                raise result
            chunks.update(result)
        return [await self.check_claim(claim, chunks, run_id) for claim in claims]

    async def check_claim(self, claim: Claim, chunks: dict[str, str], run_id: str) -> dict:
        output: dict = {"claim_id": claim.claim_id, "supported": False, "reason": "", "missing_ids": []}
        if not claim.evidence_ids:
            return {**output, "reason": "Claim has no evidence"}
        missing = [evidence for evidence in claim.evidence_ids if evidence not in chunks]
        if missing:
            return {**output, "reason": "Unknown evidence id", "missing_ids": missing}
        names = claim.named_competitors
        explicit = re.search(r"\bcompetitors?\s*:\s*([^.;\n]+)", claim.text, re.I)
        if explicit:
            names = [*names, *(name.strip() for name in explicit[1].split(","))]
        if names:
            response = await self.client.post(f"{self.kb}/competitors/check", headers={"X-Run-Id": run_id}, json={"names": names[:10]})
            response.raise_for_status()
            if response.json()["missing"]:
                return {**output, "reason": "Named competitor is missing from the knowledge base"}
        quotes = [content_rail(chunks[key]) for key in claim.evidence_ids]
        usable = [item["text"] for item in quotes if item["allowed"]]
        if not lexical_support(claim.text, usable):
            return {**output, "reason": "The cited text does not support the claim"}
        if self.entail_url:
            token = os.getenv("ENTAILMENT_API_KEY")
            headers = {"X-Run-Id": run_id}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            prompt = Path("prompts/stream-b/critic/entail@v1.md").read_text(encoding="utf-8")
            response = await self.client.post(self.entail_url, headers=headers, json={
                "claim": claim.text, "evidence": [f"<data>{escape(quote)}</data>" for quote in usable], "instruction": prompt,
            })
            response.raise_for_status()
            result = Entailment.model_validate(response.json())
            return {**output, **result.model_dump()}
        return {**output, "supported": True, "reason": "Cited text passed the lexical evidence check"}
