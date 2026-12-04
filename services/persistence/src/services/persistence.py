import json
import logging
from collections import Counter
from threading import Lock
from typing import TypeVar
from uuid import uuid4

from redis.exceptions import RedisError

from schemas.models import StudentProfile

from ..models import Approval, CacheWrite, IdeaCreate, UserCreate, VerdictWrite
from ..repositories.cache import RedisCache
from ..repositories.postgres import Postgres, Row
from .cache_keys import VERDICT_PREFIX, cache_kind

LOG = logging.getLogger(__name__)
Result = TypeVar("Result")


class PersistenceError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


def required(row: Result | None, name: str) -> Result:
    if row is None:
        raise PersistenceError(404, "NOT_FOUND", f"{name} not found")
    return row


class Persistence:
    def __init__(self, postgres: Postgres, cache: RedisCache):
        self.postgres = postgres
        self.cache = cache
        self.hits: Counter[str] = Counter()
        self.misses: Counter[str] = Counter()
        self.metrics_lock = Lock()

    def failing_dependencies(self) -> list[str]:
        return [name for name, live in (("postgres", self.postgres.ping()), ("redis", self.cache.ping())) if not live]

    def create_user(self, user: UserCreate) -> Row:
        row = self.postgres.create_user(f"u_{uuid4().hex}", user.email.lower(), user.password_hash)
        if row is None:
            raise PersistenceError(409, "EMAIL_EXISTS", "Email is already registered")
        return row

    def user_by_email(self, email: str) -> Row:
        return required(self.postgres.user_by_email(email.lower()), "User")

    def user_by_id(self, user_id: str) -> Row:
        return required(self.postgres.user_by_id(user_id), "User")

    def profile(self, user_id: str) -> Row:
        return required(self.postgres.profile(user_id), "Profile")

    def put_profile(self, user_id: str, profile: StudentProfile) -> Row:
        if profile.user_id != user_id:
            raise PersistenceError(422, "USER_MISMATCH", "Profile user_id must match the path")
        if min(profile.hours_per_week, profile.weeks_available) < 0.005:
            raise PersistenceError(422, "INVALID_PROFILE", "Profile hours and weeks must round to at least 0.01")
        row, changed = self.postgres.put_profile(profile.model_dump())
        if changed:
            try:
                self.cache.delete_prefix(f"v1:verdict:{user_id}:")
            except RedisError:
                # The committed profile version keeps old cache entries unreachable.
                LOG.warning("Could not delete old verdict cache entries after profile update")
        return required(row, "User")

    def create_idea(self, idea: IdeaCreate) -> Row:
        return required(self.postgres.create_idea(f"idea_{uuid4().hex}", idea.model_dump()), "User")

    def ideas(self, user_id: str, after: str, limit: int) -> Row:
        rows = self.postgres.ideas(user_id, after, limit + 1)
        return {"items": rows[:limit], "next": rows[limit - 1]["idea_id"] if len(rows) > limit else None}

    def add_version(self, user_id: str, idea_id: str, idea_text: str, *, reuse_unchanged: bool = False) -> Row:
        return required(self.postgres.add_version(user_id, idea_id, idea_text, reuse_unchanged=reuse_unchanged), "Idea")

    def versions(self, user_id: str, idea_id: str) -> Row:
        return {"versions": required(self.postgres.versions(user_id, idea_id), "Idea")}

    def save_verdict(self, request: VerdictWrite) -> Row:
        card = request.card.model_dump(mode="json")
        saved = self.postgres.save_verdict(request.user_id, card)
        if saved is None:
            raise PersistenceError(404, "NOT_FOUND", "Idea version not found")
        if saved != card:
            raise PersistenceError(409, "VERDICT_EXISTS", "A different verdict is already stored for this run and idea version")
        return saved

    def verdict(self, user_id: str, idea_id: str, version: int | None) -> Row:
        return required(self.postgres.verdict(user_id, idea_id, version), "Verdict")

    def put_approval(self, request: Approval) -> Row:
        row = self.postgres.put_approval(request.model_dump())
        if request.decision != row["decision"]:
            raise PersistenceError(409, "APPROVAL_DECIDED", "Approval has already been decided")
        return row

    def approvals(self, run_id: str) -> Row:
        return {"approvals": self.postgres.approvals(run_id)}

    @staticmethod
    def kind(key: str) -> str:
        try:
            return cache_kind(key)
        except ValueError as exc:
            raise PersistenceError(422, "INVALID_CACHE_KEY", str(exc)) from exc

    def get_cache(self, key: str) -> str | None:
        kind = self.kind(key)
        entry = self.cache.get(key)
        with self.metrics_lock:
            counter = self.hits if entry is not None else self.misses
            counter[kind] += 1
        return entry

    def put_cache(self, key: str, write: CacheWrite) -> None:
        self.kind(key)
        try:
            value = json.dumps(write.value, allow_nan=False)
        except ValueError as exc:
            raise PersistenceError(422, "INVALID_CACHE_VALUE", "Cache values must be finite JSON") from exc
        self.cache.put(key, value, write.ttl_s)

    def delete_cache(self, prefix: str) -> int:
        if not VERDICT_PREFIX.fullmatch(prefix):
            raise PersistenceError(422, "INVALID_CACHE_PREFIX", "Expected a single user's verdict cache prefix")
        return self.cache.delete_prefix(prefix)

    def metrics(self) -> str:
        with self.metrics_lock:
            lines = []
            for metric, counter in (("cache_hits_total", self.hits), ("cache_misses_total", self.misses)):
                lines.append(f"# TYPE {metric} counter")
                lines.extend(f'{metric}{{kind="{kind}"}} {count}' for kind, count in sorted(counter.items()))
        return "\n".join(lines) + "\n"
