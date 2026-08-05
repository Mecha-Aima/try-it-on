"""JWT verification against NeonDB Auth (Stack Auth) JWKS endpoint.

We only verify tokens here — never issue or refresh them.
Token issuance is fully delegated to NeonDB Auth / Stack Auth.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import requests
from jose import JWTError, jwt

from app.config import settings

# Simple in-process JWKS cache: refresh at most once every 5 minutes.
_jwks_cache: dict[str, Any] = {}
_jwks_last_fetched: float = 0.0
_jwks_lock = threading.Lock()
_JWKS_TTL_SECONDS = 300


def _get_jwks() -> dict[str, Any]:
    """Fetch (and cache) the JWKS from NeonDB Auth."""
    global _jwks_cache, _jwks_last_fetched

    with _jwks_lock:
        now = time.monotonic()
        if not _jwks_cache or (now - _jwks_last_fetched) > _JWKS_TTL_SECONDS:
            response = requests.get(settings.neon_auth_jwks_url, timeout=5)
            response.raise_for_status()
            _jwks_cache = response.json()
            _jwks_last_fetched = now

    return _jwks_cache


def verify_token(token: str) -> str:
    """Verify a Stack Auth JWT and return the user ID (``sub`` claim).

    Args:
        token: Raw Bearer token string from the Authorization header.

    Returns:
        The Stack Auth user ID string (e.g. ``"usr_abc123"``).

    Raises:
        JWTError: If the token is invalid, expired, or cannot be verified.
    """
    jwks = _get_jwks()
    # Stack Auth issues RS256 tokens; fall back to HS256 for local dev stubs.
    payload = jwt.decode(
        token,
        jwks,
        algorithms=["RS256", "HS256"],
        options={"verify_aud": False},  # Stack Auth does not set aud by default
    )
    sub: str | None = payload.get("sub")
    if not sub:
        raise JWTError("Token missing 'sub' claim")
    return sub
