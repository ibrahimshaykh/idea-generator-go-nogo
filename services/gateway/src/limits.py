import hashlib
from typing import cast

from redis.asyncio import Redis

BUCKET = """
local t = redis.call('TIME')
local now = t[1]*1000 + math.floor(t[2]/1000)
local capacity = tonumber(ARGV[1])
local old = redis.call('HMGET', KEYS[1], 'tokens', 'updated')
local tokens = math.min(capacity, (tonumber(old[1]) or capacity) + math.max(0, now-(tonumber(old[2]) or now))*capacity/60000)
if tokens < 1 then return math.ceil((1-tokens)*60/capacity) end
redis.call('HSET', KEYS[1], 'tokens', tokens-1, 'updated', now)
redis.call('PEXPIRE', KEYS[1], 60000)
return 0
"""
STREAM_LEASE = """
local t = redis.call('TIME')
local now = t[1]*1000 + math.floor(t[2]/1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
if ARGV[2] == 'renew' then
    if not redis.call('ZSCORE', KEYS[1], ARGV[1]) then return 0 end
elseif redis.call('ZCARD', KEYS[1]) >= 5 then
    return 0
end
redis.call('ZADD', KEYS[1], now+60000, ARGV[1])
redis.call('PEXPIRE', KEYS[1], 60000)
return 1
"""


class RedisLimits:
    def __init__(self, url: str):
        self.redis = Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)

    async def ping(self):
        return await self.redis.ping()

    async def close(self) -> None:
        await self.redis.aclose()

    async def take(self, scope: str, subject: str, size: int) -> int:
        key = hashlib.sha256(subject.encode()).hexdigest()[:32]
        return cast(int, await self.redis.eval(BUCKET, 1, f"v1:rl:{scope}:{key}:0", size))

    async def acquire_stream(self, user_id: str, lease: str) -> bool:
        return bool(await self.redis.eval(STREAM_LEASE, 1, f"v1:rl:streams:{user_id}:0", lease, "new"))

    async def renew_stream(self, user_id: str, lease: str) -> bool:
        return bool(await self.redis.eval(STREAM_LEASE, 1, f"v1:rl:streams:{user_id}:0", lease, "renew"))

    async def release_stream(self, user_id: str, lease: str) -> None:
        await self.redis.zrem(f"v1:rl:streams:{user_id}:0", lease)
