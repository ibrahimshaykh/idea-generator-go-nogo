import re

TOKEN = r"[A-Za-z0-9_.@-]{1,100}"
VERDICT_KEY = re.compile(rf"v1:verdict:{TOKEN}:{TOKEN}:[1-9][0-9]*:p[1-9][0-9]*:r{TOKEN}:w{TOKEN}:e{TOKEN}")
CACHE_KEY = re.compile(r"v1:(score|retr|fetch):[A-Za-z0-9_.@:-]{1,500}")
VERDICT_PREFIX = re.compile(rf"v1:verdict:{TOKEN}:")


def verdict_key(user_id: str, idea_id: str, version: int, profile_version: int, rubric_set: str, weights_version: str, engine: str) -> str:
    key = f"v1:verdict:{user_id}:{idea_id}:{version}:p{profile_version}:r{rubric_set}:w{weights_version}:e{engine}"
    if not VERDICT_KEY.fullmatch(key):
        raise ValueError("Verdict cache key requires a profile version, rubric set, weights version and engine version")
    return key


def cache_kind(key: str) -> str:
    if VERDICT_KEY.fullmatch(key):
        return "verdict"
    match = CACHE_KEY.fullmatch(key)
    if match:
        return match[1]
    raise ValueError("Invalid cache key")
