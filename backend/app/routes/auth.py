"""Auth routes — Phase 0 only exposes /auth/me.

Signup, login, and token refresh are handled entirely by NeonDB Auth (Stack Auth).
The frontend uses @stackframe/stack to authenticate; this endpoint just returns
the verified user's profile from neon_auth.users_sync.
"""

from fastapi import APIRouter

from app.dependencies import CurrentUser
from app.models.schemas import UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=UserOut)
def get_me(user: CurrentUser) -> UserOut:
    """Return the current authenticated user's profile."""
    return user
