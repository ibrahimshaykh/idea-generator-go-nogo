import json
from dataclasses import asdict
from typing import cast

from redis.asyncio import Redis
from redis.asyncio.lock import Lock

from .state import COUNTERS, Run

TTL = 86400
RESERVE = """
local values = {}
for i, key in ipairs(KEYS) do
    values[i] = tonumber(redis.call('GET', key) or '0')
    if values[i] + tonumber(ARGV[i]) > tonumber(ARGV[i + #KEYS]) then return {i} end
end
for i, key in ipairs(KEYS) do
    values[i] = redis.call('INCRBY', key, ARGV[i])
    redis.call('EXPIRE', key, ARGV[#KEYS * 2 + 1])
end
return values
"""


class Store:
    def __init__(self, url: str):
        self.redis = Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)

    async def close(self) -> None:
        await self.redis.aclose()

    async def ping(self) -> bool:
        return bool(await self.redis.ping())

    async def save(self, run: Run) -> None:
        key = f"v1:run:{run.run_id}"
        async with self.redis.pipeline() as pipe:
            pipe.hset(key, mapping={"status": run.status, "kind": run.kind, "data": json.dumps(asdict(run), separators=(",", ":"))})
            pipe.expire(key, TTL)
            await pipe.execute()

    async def load(self, run_id: str) -> Run | None:
        raw = await self.redis.hget(f"v1:run:{run_id}", "data")
        return Run(**json.loads(raw)) if raw is not None else None

    def lock(self, run_id: str) -> Lock:
        return self.redis.lock(f"v1:run:{run_id}:lock", timeout=30, blocking_timeout=2)

    async def reserve(self, run_id: str, limits: dict[str, int], amount: dict[str, int]) -> tuple[dict[str, int], str | None]:
        keys = [f"v1:budget:{run_id}:{name}" for name in COUNTERS]
        result = cast(list[int], await self.redis.eval(
            RESERVE, len(keys), *keys, *(amount.get(name, 0) for name in COUNTERS), *(limits[name] for name in COUNTERS), TTL,
        ))
        if len(result) == 1:
            values = await self.redis.mget(keys)
            return {name: int(value or 0) for name, value in zip(COUNTERS, values)}, COUNTERS[result[0] - 1]
        return dict(zip(COUNTERS, result)), None
