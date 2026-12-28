from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings

redis_client = Redis.from_url(
    settings.effective_redis_url,
    encoding="utf-8",
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5,
    health_check_interval=30,
)


async def check_redis_connection() -> bool:
    try:
        return bool(await redis_client.ping())
    except RedisError:
        return False


async def close_redis_connection() -> None:
    await redis_client.aclose()