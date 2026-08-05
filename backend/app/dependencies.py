"""FastAPI dependency that verifies the Stack Auth JWT and returns the current user."""

from __future__ import annotations

from typing import Annotated

import psycopg2.extras
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from app.auth_utils import verify_token
from app.db.neon import get_connection
from app.models.schemas import UserOut

_bearer = HTTPBearer()


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> UserOut:
    """Verify the Bearer JWT from NeonDB Auth; return the authenticated user.

    User profile is read from the ``neon_auth.users_sync`` view that NeonDB
    Auth maintains automatically in the project's Postgres database.

    Raises:
        401: Token is missing, invalid, expired, or user not found in the DB.
    """
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"error": {"code": "UNAUTHORIZED", "message": "Invalid or expired token"}},
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        user_id = verify_token(credentials.credentials)
    except (JWTError, Exception):
        raise unauthorized

    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, display_name, primary_email AS email, created_at
                FROM neon_auth.users_sync
                WHERE id = %s
                  AND deleted_at IS NULL
                """,
                (user_id,),
            )
            row = cur.fetchone()

    if row is None:
        raise unauthorized

    return UserOut(
        id=str(row["id"]),
        email=row["email"],
        display_name=row.get("display_name"),
        created_at=row["created_at"],
    )


CurrentUser = Annotated[UserOut, Depends(get_current_user)]
