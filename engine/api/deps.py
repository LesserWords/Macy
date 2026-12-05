"""Session cookie signing, CSRF verification, and workspace membership dependencies."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any

from fastapi import Request

from engine.api.errors import PlainAPIError

SESSION_COOKIE_NAME = "macy_session"
CSRF_COOKIE_NAME = "macy_csrf"
_DEV_FALLBACK_SECRET = "macy-dev-session-secret-change-in-prod"  # noqa: S105
_NON_LOCAL_ENVS = frozenset({"staging", "production", "prod"})


def _session_secret() -> bytes:
    secret = (
        os.environ.get("MACY_SESSION_SECRET") or os.environ.get("APP_ENCRYPTION_KEY") or ""
    ).strip()
    if secret:
        return secret.encode("utf-8")
    env = (os.environ.get("APP_ENV") or os.environ.get("ENV") or "development").strip().lower()
    if env in _NON_LOCAL_ENVS:
        raise PlainAPIError(
            status_code=500,
            code="CONFIG_ERROR",
            user_message="Session signing secret is not configured.",
            recovery_hint=(
                "Set MACY_SESSION_SECRET or APP_ENCRYPTION_KEY in the server environment."
            ),
        )
    return _DEV_FALLBACK_SECRET.encode("utf-8")


def sign_session_token(*, user_id: uuid.UUID, email: str, ttl_seconds: int = 86400) -> str:
    """Create an HMAC-SHA256 signed session cookie token."""
    payload = {
        "user_id": str(user_id),
        "email": email,
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    sig = hmac.new(_session_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str | None) -> dict[str, Any] | None:
    """Verify HMAC-SHA256 signed session cookie token and expiration."""
    if not token or "." not in token:
        return None
    b64, _, provided_sig = token.partition(".")
    expected_sig = hmac.new(_session_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None
    padded = b64 + "=" * (-len(b64) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if int(data.get("exp", 0)) <= int(time.time()):
        return None
    return {"user_id": uuid.UUID(str(data["user_id"])), "email": str(data["email"])}


def get_current_user(request: Request) -> dict[str, Any]:
    """Extract and verify the authenticated session user from HttpOnly cookie."""
    parsed = verify_session_token(request.cookies.get(SESSION_COOKIE_NAME))
    if parsed is None:
        raise PlainAPIError(
            status_code=401,
            code="AUTH_REQUIRED",
            user_message="Please sign in to continue.",
            recovery_hint="Sign in with your Macy account email and password.",
        )
    return parsed


def require_csrf(request: Request) -> None:
    """Verify X-CSRF-Token header matches macy_csrf cookie in constant time."""
    cookie_tok = request.cookies.get(CSRF_COOKIE_NAME, "")
    header_tok = request.headers.get("X-CSRF-Token", "")
    if not cookie_tok or not header_tok or not hmac.compare_digest(cookie_tok, header_tok):
        raise PlainAPIError(
            status_code=403,
            code="CSRF_INVALID",
            user_message="Your session security token is missing or expired.",
            recovery_hint="Refresh the page and try submitting again.",
        )
