
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from redis.exceptions import RedisError

from app.core.deps import get_current_user
from app.core.redis import redis_client
from app.models.user import User

RATE_LIMIT_SCRIPT = """
local count = redis.call("INCR", KEYS[1])

if count == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end

return count
"""


def rate_limit(
    max_requests: int = 30,
    window_seconds: int = 60,
):
    if max_requests < 1 or window_seconds < 1:
        raise ValueError("Rate limit and window must be positive")

    async def limiter(
        request: Request,
        current_user: Annotated[User, Depends(get_current_user)],
    ):
        key = (
            f"rate_limit:{current_user.id}:"
            f"{request.method}:{request.scope['route'].path}"
        )

        try:
            count = int(
                await redis_client.eval(
                    RATE_LIMIT_SCRIPT,
                    1,
                    key,
                    window_seconds,
                )
            )

            if count > max_requests:
                ttl = await redis_client.ttl(key)

                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please try again later.",
                    headers={"Retry-After": str(max(ttl, 1))},
                )

        except RedisError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Rate limiting service is temporarily unavailable.",
            ) from exc

    return limiter
