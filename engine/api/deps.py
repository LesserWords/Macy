"""Server-side session lookup, cookie flags, and CSRF verification (ADR-040, H1-06)."""

from __future__ import annotations

import hmac
import os
from typing import Any

from fastapi import Request

from engine import services
from engine.api.errors import PlainAPIError

SESSION_COOKIE_NAME = "macy_session"
CSRF_COOKIE_NAME = "macy_csrf"
_NON_LOCAL_ENVS = frozenset({"staging", "production", "prod"})


def cookie_secure() -> bool:
    """Session and CSRF cookies need HTTPS outside local environments (H1-06)."""
    env = (os.environ.get("APP_ENV") or os.environ.get("ENV") or "development").strip().lower()
    return env in _NON_LOCAL_ENVS


def get_current_user(request: Request) -> dict[str, Any]:
    """Resolve the server-side session named by the HttpOnly cookie (ADR-040)."""
    parsed = services.resolve_user_session(raw_token=request.cookies.get(SESSION_COOKIE_NAME))
    if parsed is None:
        raise PlainAPIError(
            status_code=401,
            code="AUTH_REQUIRED",
            user_message="Please sign in to continue.",
            recovery_hint="Sign in to Macy Studio.",
        )
    return parsed


def require_csrf(request: Request) -> None:
    """Verify X-CSRF-Token header matches macy_csrf cookie in constant time."""
    cookie_tok = request.cookies.get(CSRF_COOKIE_NAME, "")
    header_tok = request.headers.get("X-CSRF-Token", "")
    # Bytes: compare_digest raises on text with characters outside ASCII.
    if not cookie_tok or not hmac.compare_digest(cookie_tok.encode(), header_tok.encode()):
        raise PlainAPIError(
            status_code=403,
            code="CSRF_INVALID",
            user_message="Your session security token is missing or expired.",
            recovery_hint="Refresh the page and try submitting again.",
        )


# Publication fields a route returns. The publisher's raw response and error stay on the server.
PUBLICATION_FIELDS = (
    "id",
    "draft_id",
    "destination",
    "mode",
    "status",
    "url",
    "title",
    "published_at",
)
