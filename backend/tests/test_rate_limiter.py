
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from redis.exceptions import RedisError

from app.core.rate_limiter import rate_limit


def create_mock_request():
    request = SimpleNamespace()
    request.method = "POST"
    request.url = SimpleNamespace(
        path="/chat/conversations/123/messages"
    )
    request.scope = {
        "route": SimpleNamespace(
            path="/chat/conversations/{conversation_id}/messages"
        )
    }
    return request


def create_mock_user():
    return SimpleNamespace(id="user-123")


def test_rate_limit_allows_requests():
    async def run_test():
        limiter = rate_limit(max_requests=2, window_seconds=60)

        with patch(
            "app.core.rate_limiter.redis_client.eval",
            new_callable=AsyncMock,
            return_value=1,
        ):
            await limiter(create_mock_request(), create_mock_user())

    asyncio.run(run_test())


def test_rate_limit_returns_429():
    async def run_test():
        limiter = rate_limit(max_requests=1, window_seconds=60)

        with (
            patch(
                "app.core.rate_limiter.redis_client.eval",
                new_callable=AsyncMock,
                return_value=2,
            ),
            patch(
                "app.core.rate_limiter.redis_client.ttl",
                new_callable=AsyncMock,
                return_value=45,
            ),
            pytest.raises(HTTPException) as exc_info,
        ):
            await limiter(create_mock_request(), create_mock_user())

        assert exc_info.value.status_code == 429
        assert exc_info.value.headers["Retry-After"] == "45"

    asyncio.run(run_test())


def test_rate_limit_returns_503_when_redis_fails():
    async def run_test():
        limiter = rate_limit(max_requests=2, window_seconds=60)

        with (
            patch(
                "app.core.rate_limiter.redis_client.eval",
                new_callable=AsyncMock,
                side_effect=RedisError("Redis unavailable"),
            ),
            pytest.raises(HTTPException) as exc_info,
        ):
            await limiter(create_mock_request(), create_mock_user())

        assert exc_info.value.status_code == 503

    asyncio.run(run_test())
