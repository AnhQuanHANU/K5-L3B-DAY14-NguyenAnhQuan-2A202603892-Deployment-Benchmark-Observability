"""Ket noi Redis dung chung cho rate limiter va cost guard."""
import redis

from app.config import settings

r = (
    redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=1.5,
        socket_timeout=1.5,
    )
    if settings.redis_url
    else None
)


def redis_healthy() -> bool:
    """Ping Redis; tra ve False neu khong cau hinh hoac mat ket noi."""
    if r is None:
        return False
    try:
        return bool(r.ping())
    except Exception:
        return False
