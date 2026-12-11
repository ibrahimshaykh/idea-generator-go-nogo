import asyncio
import hashlib
import json
import logging
import re
from contextlib import suppress
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

from pydantic import ValidationError
from redis.exceptions import RedisError

from schemas.models import DIMENSIONS, EvidenceItem, StudentProfile, Verdict

from .state import COST_UNIT, TERMINAL, Run, transition
from .storage import Store
from .transport import BackendError, Backends

LOG = logging.getLogger(__name__)
CUSTOMER = re.compile(r"\bfor ([^.!?;\n]{2,120})", re.IGNORECASE)
EVIDENCE_PLATFORMS = ("hackernews", "github", "devto")


class BudgetExhausted(Exception):
    pass


def evidence_item(item: dict) -> dict:
    return EvidenceItem.model_validate({key: item[key] for key in EvidenceItem.model_fields}).model_dump(mode="json")


def input_idea(payload: dict) -> dict:
    text = payload["idea_text"]
    customer = CUSTOMER.search(text)
    competitors = re.search(r"\bcompetitors?:\s*([^.!?;\n]+)", text, re.IGNORECASE)
    features = [line[2:].strip() for line in text.splitlines() if line.startswith(("- ", "* "))][:30]
    return {
        "title": payload.get("title") or text.splitlines()[0][:120],
        "text": text[:3000],
        "core_features": payload.get("core_features") or features,
        "customer": payload.get("target_user") or (customer[1].strip() if customer else ""),
        "niche": payload.get("niche", ""),
        "named_competitors": [item.strip() for item in competitors[1].split(",") if item.strip()][:20] if competitors else [],
    }


class Workflow:
    def __init__(self, store: Store, backends: Backends, policy: dict, rubric_set: str, weights_version: str):
        self.store = store
        self.backends = backends
        self.policy = policy
        self.rubric_set = rubric_set
        self.weights_version = weights_version
        self.tasks: set[asyncio.Task] = set()

    async def close(self) -> None:
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.backends.close()
        await self.store.close()

    async def owned(self, run_id: str, user_id: str) -> Run:
        run = await self.store.load(run_id)
        if run is None:
            raise BackendError(404, "NOT_FOUND", "Run not found or expired")
        if run.user_id != user_id:
            raise BackendError(403, "FORBIDDEN", "This run belongs to another user")
        return run

    def limits(self, run: Run) -> dict[str, int]:
        config = self.policy["discover" if run.parent_id or run.kind == "discover" else "validate"]
        return {
            "pages": int(config["max_pages"]), "steps": int(config["max_steps"]), "tokens": int(config["max_tokens"]),
            "cost_micro_usd": round(config["max_cost_usd"] * COST_UNIT),
        }

    async def charge(self, run: Run, **amount: int) -> None:
        run.spent, cap = await self.store.reserve(run.parent_id or run.run_id, self.limits(run), amount)
        if cap is not None:
            raise BudgetExhausted(cap)

    async def emit(self, run: Run, event: str, data: dict) -> int:
        step = len(run.events) + 1
        run.events.append({"id": step, "event": event, "data": data})
        await self.store.save(run)
        return step

    async def trace(self, run: Run, agent: str, kind: str, stage: str, *, step: int, **fields) -> None:
        record = {
            "run_id": run.run_id, "step_id": step, "agent": agent, "kind": kind, "tool": stage,
            "input": "", "output": "", "ts": datetime.now(UTC).isoformat(), **fields,
        }
        run.traces.append(record)
        await self.store.save(run)
        if "agentops" in self.backends.urls:
            try:
                await self.backends.call("agentops", "POST", "/trace", run_id=run.run_id, body=record)
            except BackendError:
                LOG.warning("AgentOps trace delivery failed for run %s", run.run_id)

    async def move(self, run: Run, event: str = "complete", *, rounds: int = 0) -> None:
        previous = run.phase
        run.phase, _ = transition(run.kind, previous, event, rounds)
        step = await self.emit(run, "agent_started", {"agent": run.phase, "step_id": len(run.events) + 1})
        await self.trace(run, "orchestrator", "decision", event, step=step, input=previous, output=run.phase)

    async def tool(
        self, run: Run, service: str, method: str, path: str, *, body: dict | None = None, params: dict | None = None,
        retry: bool = False,
    ):
        await self.charge(run, steps=1)
        step = await self.emit(run, "tool_call", {
            "agent": run.phase, "tool": f"{service}{path}", "input_summary": path, "step_id": len(run.events) + 1,
        })
        started = perf_counter()
        retry_count = 0

        async def on_retry(number: int, code: str) -> None:
            nonlocal retry_count
            await self.charge(run, steps=1)
            retry_count = number
            decision = await self.emit(run, "agent_started", {"agent": service, "step_id": len(run.events) + 1})
            await self.trace(run, service, "decision", "retry", step=decision, input=code, retries=number)

        try:
            answer = await self.backends.call(
                service, method, path, run_id=run.parent_id or run.run_id, body=body, params=params, retry=retry, on_retry=on_retry,
            )
        except BackendError as exc:
            await self.emit(run, "tool_result", {
                "step_id": step, "latency_ms": round((perf_counter() - started) * 1000), "cache_hit": False, "error": exc.code,
            })
            await self.trace(run, service, "tool_call", f"{service}{path}", step=step, retries=retry_count, error=exc.code)
            raise
        duration = round((perf_counter() - started) * 1000)
        cache_hit = bool(answer.get("from_cache")) if isinstance(answer, dict) else False
        await self.emit(run, "tool_result", {"step_id": step, "latency_ms": duration, "cache_hit": cache_hit})
        await self.trace(
            run, service, "tool_call", f"{service}{path}", step=step, retries=retry_count, latency_ms=duration, cache_hit=cache_hit,
            input=json.dumps({"body": body, "params": params}, sort_keys=True), output=json.dumps(answer, sort_keys=True),
        )
        return answer

    async def profile(self, run: Run) -> None:
        result = await self.backends.call("persistence", "GET", f"/profiles/{run.user_id}", run_id=run.run_id)
        run.context["profile_version"] = result["profile_version"]
        run.context["profile"] = StudentProfile.model_validate({
            field: result[field] for field in StudentProfile.model_fields if field in result
        }).model_dump(mode="json")

    async def prepare(self, kind: str, user_id: str, payload: dict, *, parent: Run | None = None) -> Run:
        run = Run(f"run_{uuid4().hex}", user_id, kind, payload, parent_id=parent.run_id if parent else None)
        if parent is None:
            await self.profile(run)
        else:
            run.context.update({key: parent.context[key] for key in ("profile", "profile_version")})
        if kind == "validate":
            run.context["idea"] = input_idea(payload)
            run.context["original_text"] = payload["idea_text"]
        if kind == "whatif":
            await self.load_base(run)
        if kind != "discover":
            await self.new_idea_version(run)
        await self.emit(run, "run_started", {"run_id": run.run_id, "kind": run.public()["kind"]})
        return run

    async def new_idea_version(self, run: Run) -> None:
        previous = run.payload.get("idea_id")
        if previous:
            result = await self.backends.call(
                "persistence", "POST", f"/ideas/{previous}/versions", run_id=run.run_id,
                body={
                    "user_id": run.user_id, "text": run.context.get("original_text", run.context["idea"]["text"]),
                    "reuse_unchanged": run.kind == "validate",
                },
            )
        else:
            result = await self.backends.call("persistence", "POST", "/ideas", run_id=run.run_id, body={
                "user_id": run.user_id, "title": run.context["idea"]["title"], "text": run.payload["idea_text"],
                "source": "generated" if run.parent_id else "own",
            })
        run.idea_id, run.version = result["idea_id"], result["version"]

    async def load_base(self, run: Run) -> dict:
        idea_id = run.payload["idea_id"]
        card = await self.backends.call("persistence", "GET", "/verdicts", params={"user_id": run.user_id, "idea_id": idea_id})
        base = await self.store.load(card["run_id"])
        if base is None or "evaluation" not in base.context:
            raise BackendError(410, "RUN_EXPIRED", "The earlier scoring context has expired")
        for key in ("idea", "evidence", "evaluation", "objections"):
            if key in base.context:
                run.context[key] = base.context[key]
        run.context["original_text"] = base.payload.get("idea_text", base.context["idea"]["text"])
        return card

    def schedule(self, run: Run) -> None:
        task = asyncio.create_task(self.execute(run))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def execute(self, run: Run) -> None:
        try:
            if run.kind == "discover":
                await self.discover(run)
            elif run.kind == "whatif":
                await self.whatif(run)
            else:
                await self.validate(run)
        except BudgetExhausted as exc:
            await self.move(run, "budget")
            await self.emit(run, "error", {"code": "BUDGET_EXCEEDED", "message": f"Run reached its {exc} cap"})
        except (BackendError, KeyError, ValidationError, ValueError, TypeError) as exc:
            over_budget = isinstance(exc, BackendError) and exc.status == 402
            if over_budget:
                run.spent, _ = await self.store.reserve(run.parent_id or run.run_id, self.limits(run), {})
            await self.move(run, "budget" if over_budget else "fail")
            code = exc.code if isinstance(exc, BackendError) else "INVALID_AGENT_RESULT"
            message = str(exc) if isinstance(exc, BackendError) else "A workflow input or result was invalid"
            await self.emit(run, "error", {"code": code, "message": message})
        except asyncio.CancelledError:
            with suppress(RedisError):
                await self.move(run, "fail")
                await self.emit(run, "error", {"code": "WORKER_STOPPED", "message": "The worker shut down"})
                await self.emit(run, "run_finished", {"status": run.status})
            raise
        except RedisError:
            LOG.exception("Run state could not be saved for %s", run.run_id)
            return
        if run.phase in TERMINAL:
            await self.emit(run, "run_finished", {"status": run.status})

    async def guard(self, run: Run, value: str) -> str:
        if "critic" not in self.backends.urls:
            return value
        check = await self.tool(run, "critic", "POST", "/guard/input", body={"text": value}, retry=True)
        if not check["allowed"]:
            raise BackendError(422, "INPUT_BLOCKED", "Input did not pass the safety rail")
        return check.get("text", value)

    async def search_evidence(self, run: Run, k: int, source: str | None = None) -> list[dict]:
        body = {"query": run.context["idea"]["text"], "k": k, "run_id": run.parent_id or run.run_id}
        if source is not None:
            body["filters"] = {"source": [source]}
        try:
            result = await self.tool(run, "kb", "POST", "/search", body=body, retry=True)
        except BackendError as exc:
            if exc.status not in {502, 503, 504}:
                raise
            return []
        return result["items"]

    async def add_evidence(self, run: Run, rows: list[dict], items: dict[str, dict], seen: set[str]) -> None:
        for raw in rows:
            item = evidence_item(raw)
            evidence_id = item["evidence_id"]
            if evidence_id in seen:
                continue
            seen.add(evidence_id)
            if "critic" in self.backends.urls:
                rail = await self.tool(run, "critic", "POST", "/guard/content", body={
                    "text": item["quote"], "source_url": item["url"], "evidence_id": item["evidence_id"],
                })
                if not rail["allowed"]:
                    await self.emit(run, "blocked_injection", {"source_url": item["url"], "rule": rail.get("rule", "content")})
                    continue
            items[evidence_id] = item

    async def evidence(self, run: Run) -> list[dict]:
        rows = await self.search_evidence(run, 12)
        items: dict[str, dict] = {}
        seen: set[str] = set()
        await self.add_evidence(run, rows, items, seen)
        platforms = {item["source"] for item in items.values()}
        if rows and (len(platforms) < 2 or len({item["card_id"] for item in items.values()}) < 3):
            for source in EVIDENCE_PLATFORMS:
                if source not in platforms:
                    await self.add_evidence(run, await self.search_evidence(run, 4, source), items, seen)
        return list(items.values())

    async def search_deep(self, run: Run) -> bool:
        if run.context["evidence"] or "scouts" not in self.backends.urls or run.parent_id:
            return True
        decision = run.context.get("deep_search")
        estimate = float(self.policy.get("deep_search_estimate_usd", 0.21))
        cap = self.limits(run)["cost_micro_usd"] / COST_UNIT
        spent = run.spent["cost_micro_usd"] / COST_UNIT
        approval_needed = estimate > self.policy["approval_required_above_usd"] or spent + estimate > cap
        if decision is None and "critic" in self.backends.urls:
            rail = await self.tool(run, "critic", "POST", "/guard/action", body={
                "action": "deep_search", "estimated_cost_usd": estimate, "spent_usd": spent, "caps": {"max_cost_usd": cap},
            })
            approval_needed = approval_needed or rail["requires_approval"]
        if decision is None and approval_needed:
            run.pending_approval = {
                "approval_id": f"approval_{uuid4().hex}", "action": "deep_search", "estimated_cost_usd": estimate,
                "spent_usd": spent, "cap_usd": cap,
            }
            await self.backends.call("persistence", "PUT", "/approvals", run_id=run.run_id, body={
                "run_id": run.run_id, "action": "deep_search", "decision": "pending", "cost_usd": estimate,
            })
            await self.move(run, "approval")
            await self.emit(run, "approval_required", run.pending_approval)
            return False
        if decision != "declined":
            # ponytail: charges the policy estimate, not a metered bill; meter real spend when a paid source exists
            await self.charge(run, cost_micro_usd=round(estimate * COST_UNIT))
            collection = await self.tool(run, "scouts", "POST", "/scout", body={
                "source": "hackernews", "query": run.context["idea"]["title"], "run_id": run.run_id,
            })
            if collection.get("blocked_injections"):
                await self.emit(run, "blocked_injection", {"source_url": "https://news.ycombinator.com/", "rule": "scout_sanitiser"})
            run.context["evidence"] = await self.evidence(run)
        return True

    async def validate(self, run: Run) -> None:
        if run.phase == "intake":
            run.context["idea"]["text"] = await self.guard(run, run.context["idea"]["text"])
            if not run.context["idea"]["customer"] and run.parent_id is None:
                run.pending_question = {
                    "question_id": f"question_{uuid4().hex}", "text": "Who is the primary user for this idea?",
                    "why_it_changes_result": "The intended user changes the demand and competitor evidence used for scoring.",
                }
                await self.move(run, "ask")
                await self.emit(run, "question", run.pending_question)
                return
            await self.move(run)
        cached = await self.cached_verdict(run)
        if cached is not None:
            while run.phase != "card":
                await self.move(run)
            card = {**cached, "run_id": run.run_id}
            run.result = await self.tool(run, "persistence", "POST", "/verdicts", body={"user_id": run.user_id, "card": card})
            run.context["cache_hit"] = True
            await self.emit(run, "verdict_ready", {name: card[name] for name in ("idea_id", "version", "verdict", "stability")})
            await self.move(run)
            return
        if "evidence" not in run.context:
            run.context["evidence"] = await self.evidence(run)
        if not await self.search_deep(run):
            return
        await self.move(run)
        run.context["evaluation"] = await self.score(run)
        await self.move(run)
        await self.finish_card(run)

    async def score(self, run: Run, dimension: str | None = None) -> dict:
        body = {
            key: run.context[key] for key in ("idea", "profile", "evidence")
        }
        if dimension is not None:
            body["dimension"] = dimension
        fingerprint = hashlib.sha256(json.dumps({
            **body, "rubrics": self.rubric_set, "profile_version": run.context["profile_version"],
        }, sort_keys=True).encode()).hexdigest()[:16]
        scores = run.context.setdefault("stage_scores", {})
        if fingerprint in scores:
            return scores[fingerprint]
        body["run_id"] = run.parent_id or run.run_id
        try:
            scores[fingerprint] = await self.tool(
                run, "validators", "POST", "/score-one" if dimension else "/validate-idea", body=body, retry=True,
            )
            return scores[fingerprint]
        except BackendError as exc:
            if exc.status not in {502, 503, 504} or dimension is not None:
                raise
            run.context["evidence"] = []
            return {
                "scores": [
                    {"dimension": dim, "score": None, "confidence": 0, "abstained": True, "reason": "Validator unavailable",
                     "rubric_version": f"{dim}@v1", "model": "unavailable", "evidence_ids": []}
                    for dim in DIMENSIONS
                ],
                "gate_inputs": {"n_sources": 0, "n_platforms": 0, "estimated_effort_hours": 0,
                                "risk_blockers": [], "duplicate_products": []},
            }

    @staticmethod
    def cache_key(run: Run, rubrics: str, weights: str, engine: str) -> str:
        return f"v1:verdict:{run.user_id}:{run.idea_id}:{run.version}:p{run.context['profile_version']}:r{rubrics}:w{weights}:e{engine}"

    async def cached_verdict(self, run: Run) -> dict | None:
        key = self.cache_key(run, self.rubric_set, self.weights_version, "m11@v1")
        try:
            cached = await self.backends.call("persistence", "GET", f"/cache/{key}", run_id=run.run_id)
        except BackendError as exc:
            if exc.status == 404 or exc.status >= 500:
                return None
            raise
        value = cached["value"]
        if not isinstance(value, dict) or value.get("idea") != run.context["idea"]:
            return None
        step = await self.emit(run, "tool_result", {"step_id": len(run.events) + 1, "latency_ms": 0, "cache_hit": True})
        await self.trace(run, "persistence", "decision", "verdict_cache_hit", step=step, cache_hit=True)
        run.context.update(evaluation=value["evaluation"], evidence=value["card"]["evidence"])
        return value["card"]

    def verdict_request(self, run: Run) -> dict:
        return {
            "idea_id": run.idea_id, "version": run.version, "run_id": run.run_id,
            "profile": run.context["profile"], "scores": run.context["evaluation"]["scores"],
            "gate_inputs": run.context["evaluation"]["gate_inputs"], "objections": run.context.get("objections", []),
        }

    async def finish_card(self, run: Run, change: dict | None = None) -> None:
        await self.move(run)
        body = self.verdict_request(run)
        if change is not None:
            body["apply"] = change
        result = await self.tool(run, "verdict", "POST", "/whatif" if change else "/verdict", body=body, retry=True)
        if run.kind == "validate":
            await self.move(run)
        await self.move(run)
        card = {**Verdict.model_validate(result).model_dump(mode="json"), "evidence": run.context["evidence"]}
        await self.move(run)
        run.result = await self.tool(run, "persistence", "POST", "/verdicts", body={"user_id": run.user_id, "card": card})
        if run.kind == "validate":
            versions = card["versions"]
            key = self.cache_key(run, versions["rubrics"], versions["profile_weights"], versions["engine"])
            cached = {"idea": run.context["idea"], "evaluation": run.context["evaluation"], "card": card}
            with suppress(BackendError):
                await self.backends.call("persistence", "PUT", f"/cache/{key}", run_id=run.run_id, body={"value": cached, "ttl_s": 604800})
        await self.emit(run, "verdict_ready", {name: card[name] for name in ("idea_id", "version", "verdict", "stability")})
        await self.move(run)

    async def whatif(self, run: Run) -> None:
        await self.move(run)
        change = run.payload["apply"]
        selected = change["dimension"]
        rescore = await self.score(run, selected)
        score, = rescore["scores"]
        if score["dimension"] != selected:
            raise BackendError(502, "INVALID_AGENT_RESULT", "The selected scorer returned a different dimension")
        previous = run.context["evaluation"]
        previous["scores"] = [score if item["dimension"] == selected else item for item in previous["scores"]]
        await self.move(run)
        await self.finish_card(run, change)

    async def discover(self, run: Run) -> None:
        await self.move(run)
        niche = run.payload.get("niche")
        params = {"niche": niche} if niche else {}
        await self.tool(run, "analyst", "GET", "/niches", retry=True)
        gaps = await self.tool(run, "analyst", "GET", "/gaps", params=params, retry=True)
        await self.move(run)
        if not gaps["gaps"]:
            await self.move(run)
            await self.move(run)
            run.result = {"ideas": [], "reason": "No evidence-backed gaps were found"}
            await self.move(run)
            return
        debate = await self.tool(run, "ideation", "POST", "/debate", body={
            "profile": run.context["profile"], "niche": niche, "gaps": gaps["gaps"], "run_id": run.run_id,
            "max_rounds": min(3, self.policy["discover"]["max_debate_rounds"]),
        }, retry=True)
        await self.move(run, "round", rounds=int(debate["rounds_used"]))
        if run.phase == "failed":
            await self.emit(run, "error", {"code": "DEBATE_CAP", "message": "Ideation exceeded three rounds"})
            return
        await self.move(run)
        parallel = asyncio.Semaphore(4)

        async def validate_one(item: dict) -> dict | None:
            async with parallel:
                try:
                    child = await self.prepare("validate", run.user_id, {
                        "idea_text": item["text"], "title": item["title"], "niche": niche or "",
                        "core_features": item.get("core_features"), "target_user": item.get("target_user"),
                    }, parent=run)
                    await self.execute(child)
                    return {**item, "idea_id": child.idea_id, "run_id": child.run_id, "card": child.result}
                except BackendError:
                    return None

        children = []
        async with asyncio.TaskGroup() as group:
            for item in debate["ideas"][:run.payload.get("max_ideas", 5)]:
                if item.get("gap_ids") and item.get("evidence_ids"):
                    children.append(group.create_task(validate_one(item)))
        await self.charge(run)
        await self.move(run)
        ideas = [item for child in children if (item := child.result()) is not None and item["card"] is not None]
        ideas.sort(key=lambda item: -(item["card"]["score"] if item["card"]["score"] is not None else -1))
        run.result = {"ideas": ideas, "rounds_used": debate["rounds_used"], "dropped": debate.get("dropped", [])}
        await self.move(run)

    async def challenge(self, user_id: str, idea_id: str, claim: dict) -> dict:
        if "critic" not in self.backends.urls:
            raise BackendError(503, "NOT_READY", "The claim critic is unavailable")
        run = Run(f"run_{uuid4().hex}", user_id, "validate", {"idea_id": idea_id})
        await self.profile(run)
        card = await self.load_base(run)
        run.idea_id, run.version = idea_id, card["version"]
        text = await self.guard(run, claim["text"])
        result = await self.tool(run, "kb", "POST", "/search", body={"query": text, "k": 4, "run_id": run.run_id}, retry=True)
        evidence = [evidence_item(raw) for raw in result["items"]]
        answer = await self.tool(run, "critic", "POST", "/check", body={
            "claims": [{"claim_id": claim["claim_id"], "text": text, "evidence_ids": [item["evidence_id"] for item in evidence]}],
            "run_id": run.run_id,
        })
        reason = answer["results"][0]
        if not reason["supported"]:
            cited = next(item["evidence_ids"] for item in card["scores"] if item["dimension"] == claim["dimension"])
            return {"claim_id": claim["claim_id"], "outcome": "defended", "reason": reason["reason"], "evidence_ids": cited}
        objections = run.context.setdefault("objections", [])
        if any(item["claim_id"] == claim["claim_id"] for item in objections):
            return {"claim_id": claim["claim_id"], "outcome": "removed", "reason": "Objection already recorded",
                    "evidence_ids": [item["evidence_id"] for item in evidence], "verdict": card}
        objections.append({"dimension": claim["dimension"], "claim_id": claim["claim_id"], "accepted": True})
        gathered = {item["evidence_id"]: item for item in [*run.context["evidence"], *evidence]}
        run.context["evidence"] = list(gathered.values())
        result = await self.tool(run, "verdict", "POST", "/verdict", body=self.verdict_request(run), retry=True)
        updated = {**Verdict.model_validate(result).model_dump(mode="json"), "evidence": run.context["evidence"]}
        await self.tool(run, "persistence", "POST", "/verdicts", body={"user_id": user_id, "card": updated})
        run.phase = "done"
        run.result = updated
        await self.store.save(run)
        return {"claim_id": claim["claim_id"], "outcome": "removed", "reason": reason["reason"],
                "evidence_ids": [item["evidence_id"] for item in evidence], "verdict": updated}
