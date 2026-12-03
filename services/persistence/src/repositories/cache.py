from typing import cast

from redis import Redis
from redis.exceptions import RedisError


class RedisCache:
    def __init__(self, url: str):
        self.client = Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)

    def ping(self) -> bool:
        try:
            return bool(self.client.ping())
        except RedisError:
            return False

    def get(self, key: str) -> str | None:
        return cast(str | None, self.client.get(key))

    def put(self, key: str, value: str, ttl_s: int) -> None:
        self.client.set(key, value, ex=ttl_s)

    def delete_prefix(self, prefix: str) -> int:
        deleted = 0
        for key in self.client.scan_iter(match=f"{prefix}*", count=100):
            deleted += cast(int, self.client.unlink(key))
        return deleted

    def close(self) -> None:
        self.client.close()
