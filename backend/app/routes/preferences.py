"""User preference routes."""

from __future__ import annotations

import psycopg2.extras
from fastapi import APIRouter

from app.db.neon import get_connection
from app.dependencies import CurrentUser
from app.models.schemas import UserPreferencesOut, UserPreferencesUpdateRequest

router = APIRouter(prefix="/users/me/preferences", tags=["preferences"])


@router.get("", response_model=UserPreferencesOut)
def get_preferences(user: CurrentUser) -> UserPreferencesOut:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT style_archetypes, favorite_colors, preferred_occasions, updated_at
                FROM user_preferences
                WHERE user_id = %s
                """,
                (user.id,),
            )
            row = cur.fetchone()

    if row is None:
        return UserPreferencesOut()

    return UserPreferencesOut(
        style_archetypes=row["style_archetypes"] or [],
        favorite_colors=row["favorite_colors"] or [],
        preferred_occasions=row["preferred_occasions"] or [],
        updated_at=row["updated_at"],
    )


@router.put("", response_model=UserPreferencesOut)
def update_preferences(body: UserPreferencesUpdateRequest, user: CurrentUser) -> UserPreferencesOut:
    style_archetypes = [value.strip() for value in body.style_archetypes if value.strip()]
    favorite_colors = [value.strip() for value in body.favorite_colors if value.strip()]
    preferred_occasions = [value.strip() for value in body.preferred_occasions if value.strip()]

    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO user_preferences (user_id, style_archetypes, favorite_colors, preferred_occasions)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (user_id)
                DO UPDATE SET style_archetypes = EXCLUDED.style_archetypes,
                              favorite_colors = EXCLUDED.favorite_colors,
                              preferred_occasions = EXCLUDED.preferred_occasions,
                              updated_at = NOW()
                RETURNING style_archetypes, favorite_colors, preferred_occasions, updated_at
                """,
                (user.id, style_archetypes, favorite_colors, preferred_occasions),
            )
            row = cur.fetchone()

    return UserPreferencesOut(
        style_archetypes=row["style_archetypes"] or [],
        favorite_colors=row["favorite_colors"] or [],
        preferred_occasions=row["preferred_occasions"] or [],
        updated_at=row["updated_at"],
    )
