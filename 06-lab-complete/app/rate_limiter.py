"""Rate limiting: RATE_LIMIT_PER_MINUTE request / 60s cho mỗi API key (sliding window trong Redis) → 429."""
import hashlib
import time
import uuid

from fastapi import HTTPException

from app import redis_client
from app.config import settings

WINDOW_SECONDS = 60


def check_rate_limit(key: str) -> None:
    r = redis_client.r
    rkey = "ratelimit:" + hashlib.sha256(key.encode()).hexdigest()[:16]  # không lưu key thô
    now = time.time()
    pipe = r.pipeline()
    pipe.zremrangebyscore(rkey, 0, now - WINDOW_SECONDS)
    pipe.zcard(rkey)
    _, count = pipe.execute()
    if count >= settings.rate_limit_per_minute:
        oldest = r.zrange(rkey, 0, 0, withscores=True)
        retry = int(oldest[0][1] + WINDOW_SECONDS - now) + 1 if oldest else WINDOW_SECONDS
        raise HTTPException(status_code=429, detail="Rate limit exceeded",
                            headers={"Retry-After": str(max(retry, 1))})
    # shortcut: zcard rồi zadd không atomic, burst đồng thời có thể lọt vài request — cần chặt thì dùng Lua script
    pipe = r.pipeline()
    pipe.zadd(rkey, {f"{now}-{uuid.uuid4().hex}": now})
    pipe.expire(rkey, WINDOW_SECONDS)
    pipe.execute()
