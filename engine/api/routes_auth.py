"""Authentication & session endpoints for Macy Studio API (ADR-036)."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from engine import services
from engine.api.deps import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    get_current_user,
    require_csrf,
    sign_session_token,
)
from engine.api.errors import PlainAPIError
from engine.passwords import AuthError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginRequest(BaseModel):
    """Credentials payload for local PBKDF2 authentication."""

    email: str
    password: str


@router.post("/login")
def login(payload: LoginRequest, response: Response) -> dict[str, Any]:
    """Authenticate local user and issue HttpOnly session + CSRF cookies."""
    try:
        user = services.authenticate_local_user(email=payload.email, password=payload.password)
    except (ValueError, PermissionError, AuthError) as exc:
        raise PlainAPIError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            user_message="Email or password is incorrect.",
            recovery_hint="Check your email and password, or request a new invite link.",
        ) from exc

    session_tok = sign_session_token(
        user_id=user["user_id"],
        email=str(user["email"]),
    )
    csrf_tok = secrets.token_urlsafe(24)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_tok,
        httponly=True,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_tok,
        httponly=False,
        samesite="lax",
        path="/",
    )
    workspaces = services.list_accessible_workspaces(user_id=user["user_id"])
    return {
        "ok": True,
        "user": {
            "user_id": str(user["user_id"]),
            "email": user["email"],
            "name": user.get("name"),
            "ui_locale": user.get("ui_locale", "pt-BR"),
        },
        "workspaces": workspaces,
    }


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(response: Response) -> dict[str, bool]:
    """Clear session and CSRF cookies."""
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:  # noqa: B008
    """Return active user identity and accessible workspaces."""
    workspaces = services.list_accessible_workspaces(user_id=user["user_id"])
    return {
        "user": {"user_id": str(user["user_id"]), "email": user["email"]},
        "workspaces": workspaces,
    }
