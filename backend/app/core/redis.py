import certifi
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings

_effective_redis_url = settings.effective_redis_url
_redis_options: dict[str, object] = {
    "encoding": "utf-8",
    "decode_responses": True,
    "socket_connect_timeout": 5,
    "socket_timeout": 5,
    "health_check_interval": 30,
}

if _effective_redis_url.startswith("rediss://"):
    _redis_options["ssl_ca_certs"] = certifi.where()
    _redis_options["ssl_cert_reqs"] = "required"

redis_client = Redis.from_url(_effective_redis_url, **_redis_options)


async def check_redis_connection() -> bool:
    try:
        return bool(await redis_client.ping())
    except RedisError:
        return False


async def close_redis_connection() -> None:
    await redis_client.aclose()