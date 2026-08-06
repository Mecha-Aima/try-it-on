"""FastAPI dependency that verifies the Stack Auth JWT and returns the current user."""

from __future__ import annotations

from typing import Annotated

import psycopg2.extras
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from app.auth_utils import verify_token
from app.config import settings
from app.db.neon import get_connection
from app.models.schemas import UserOut

from datetime import datetime, timezone

_bearer = HTTPBearer(auto_error=False)

def _get_dev_user() -> UserOut:
    dev_id = settings.dev_user_id or "dev-user-default"
    return UserOut(
        id=dev_id,
        email=f"{dev_id}@example.com",
        display_name=f"Dev ({dev_id})",
        created_at=datetime(2026, 8, 6, 3, 34, 56, tzinfo=timezone.utc),
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> UserOut:
    """Verify the Bearer JWT from NeonDB Auth; fall back to dev user if unauthenticated."""
    if not credentials or not credentials.credentials:
        return _get_dev_user()

    try:
        user_id = verify_token(credentials.credentials)
    except (JWTError, Exception):
        return _get_dev_user()

    try:
        with get_connection() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, name AS display_name, email, "createdAt" AS created_at
                    FROM neon_auth.user
                    WHERE id = %s
                    """,
                    (user_id,),
                )
                row = cur.fetchone()

                if row is None:
                    cur.execute(
                        """
                        SELECT id, display_name, primary_email AS email, created_at
                        FROM neon_auth.users_sync
                        WHERE id = %s
                          AND (deleted_at IS NULL OR deleted_at > NOW())
                        """,
                        (user_id,),
                    )
                    row = cur.fetchone()

        if row is not None:
            return UserOut(
                id=str(row["id"]),
                email=row["email"],
                display_name=row.get("display_name"),
                created_at=row["created_at"],
            )
    except Exception:
        pass

    return _get_dev_user()


CurrentUser = Annotated[UserOut, Depends(get_current_user)]

