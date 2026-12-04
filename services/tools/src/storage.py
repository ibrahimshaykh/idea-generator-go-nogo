from typing import cast

from redis.asyncio import Redis

TOKEN_BUCKET = """
local t = redis.call('TIME')
local now = t[1]*1000 + math.floor(t[2]/1000)
local rate = tonumber(ARGV[1])
local old = redis.call('HMGET', KEYS[1], 'tokens', 'updated')
local tokens = math.min(rate, (tonumber(old[1]) or rate) + math.max(0, now-(tonumber(old[2]) or now))*rate/60000)
if tokens < 1 then return math.ceil((1-tokens)*60/rate) end
redis.call('HSET', KEYS[1], 'tokens', tokens-1, 'updated', now)
redis.call('PEXPIRE', KEYS[1], 60000)
return 0
"""
PAGE = """
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
local cost = tonumber(redis.call('GET', KEYS[2]) or '0')
if used >= tonumber(ARGV[1]) then return 1 end
if cost >= tonumber(ARGV[2]) then return 2 end
redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], 86400)
return 0
"""


class ToolStorage:
    def __init__(self, url: str):
        self.redis = Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)

    async def close(self) -> None:
        await self.redis.aclose()

    async def ping(self) -> bool:
        return bool(await self.redis.ping())

    async def get(self, key: str) -> str | None:
        return await self.redis.get(key)

    async def put(self, key: str, data: str, ttl: int) -> None:
        await self.redis.set(key, data, ex=ttl)

    async def take(self, host: str, rate: int) -> int:
        return cast(int, await self.redis.eval(TOKEN_BUCKET, 1, f"v1:rl:fetch:{host}:0", rate))

    async def page(self, run_id: str, policy: dict) -> str | None:
        kind = await self.redis.hget(f"v1:run:{run_id}", "kind")
        mode = "discover" if kind == "discover" else "validate"
        limits = policy[mode]
        outcome = cast(int, await self.redis.eval(
            PAGE, 2, f"v1:budget:{run_id}:pages", f"v1:budget:{run_id}:cost_micro_usd",
            limits["max_pages"], round(limits["max_cost_usd"] * 1_000_000),
        ))
        return (None, "pages", "cost")[outcome]
