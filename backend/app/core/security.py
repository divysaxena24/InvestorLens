
import logging

import jwt
from fastapi import HTTPException, status
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientError, PyJWTError

from app.core.config import settings

logger = logging.getLogger(__name__)

# Clerk's public JSON Web Key Set endpoint
JWKS_URL = f"{settings.CLERK_ISSUER.rstrip('/')}/.well-known/jwks.json"

# Fetch and cache Clerk's public signing keys
jwks_client = PyJWKClient(JWKS_URL)


def verify_clerk_token(token: str) -> dict:
    """Verify a Clerk session JWT and return its claims."""

    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=settings.CLERK_ISSUER,
            options={
                "require": ["exp", "iat", "sub"],
            },
        )

        return payload

    except (PyJWTError, PyJWKClientError) as exc:
        logger.warning(
            "Clerk JWT verification failed: %s: %s",
            type(exc).__name__,
            exc,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
