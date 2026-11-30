"""Rate limiting su dung Redis sliding window (tieu chi 7)."""
import secrets
import time

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r


def check_rate_limit(key: str) -> None:
    """Gioi han toi da RATE_LIMIT_PER_MINUTE request / 60s cho moi API key."""
    if r is None:
        return

    now = time.time()
    window_start = now - 60.0
    redis_key = f"rate_limit:{key}"

    try:
        pipe = r.pipeline()
        pipe.zremrangebyscore(redis_key, 0, window_start)
        pipe.zcard(redis_key)
        _, current_count = pipe.execute()

        if current_count >= settings.rate_limit_per_minute:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": "60"},
            )

        member = f"{now:.6f}:{secrets.token_hex(4)}"
        pipe = r.pipeline()
        pipe.zadd(redis_key, {member: now})
        pipe.expire(redis_key, 65)
        pipe.execute()
    except HTTPException:
        raise
    except Exception:
        # Fail-open neu Redis tam gian doan de tranh cat ngang he thong
        return
