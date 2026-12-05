"""OAuth consent page served by Studio with the Studio session (ADR-040, H1-05).

Consent never asks for a password: the signed-in user picks a workspace and approves.
The page names the client and the host that receives the code, and cannot be framed.
"""

from __future__ import annotations

import hmac
import html
import secrets
from typing import Any
from urllib.parse import urlencode, urlparse

from mcp.server.auth.provider import construct_redirect_uri
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Route

from engine import services
from engine.api.deps import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME, cookie_secure

CONSENT_PATH = "/oauth/consent"
_NO_FRAMES = {"X-Frame-Options": "DENY", "Content-Security-Policy": "frame-ancestors 'none'"}
_BODY_STYLE = (
    "font-family:sans-serif;max-width:440px;margin:48px auto;padding:24px;"
    "border:1px solid #e5e7eb;border-radius:12px"
)
_FIELD_STYLE = "width:100%;padding:8px;margin:6px 0 16px"
_BUTTON_STYLE = (
    "width:100%;padding:10px;background:#111827;color:#fff;border:none;"
    "border-radius:8px;cursor:pointer"
)


def _page(body: str, status_code: int = 200) -> HTMLResponse:
    return HTMLResponse(
        f"<!doctype html><html><body style='{_BODY_STYLE}'>{body}</body></html>",
        status_code=status_code,
        headers=_NO_FRAMES,
    )


def _consent_page(
    request_id: str, csrf: str, user: dict[str, Any], error: str | None, status_code: int
) -> HTMLResponse:
    """Render the approval form, or a plain 400 page when the request is unknown or expired."""
    err = f"<p style='color:#b91c1c'>{html.escape(error)}</p>" if error else ""
    pending = services.get_oauth_consent_request(pending_request_id=request_id)
    if pending is None:
        return _page(
            "<h2>Connection request expired</h2>"
            f"{err}<p>Start the connection again from your AI app.</p>",
            400,
        )
    client = html.escape(str(pending["client_name"]))
    host = html.escape(urlparse(str(pending["redirect_uri"])).hostname or "")
    options = "".join(
        f"<option value='{html.escape(str(w['slug']))}'>{html.escape(str(w['name']))}</option>"
        for w in services.list_accessible_workspaces(user_id=user["user_id"])
    )
    return _page(
        f"<h2>Connect {client} to Macy</h2>{err}"
        f"<p><strong>{client}</strong> (name chosen by the app) asks to use Macy tools with "
        "your role in the workspace you pick.</p>"
        f"<p>After you approve, Macy sends you to <strong>{host}</strong>.</p>"
        f"<form method='post' action='{CONSENT_PATH}'>"
        f"<input type='hidden' name='request_id' value='{html.escape(request_id)}'/>"
        f"<input type='hidden' name='csrf_token' value='{html.escape(csrf)}'/>"
        f"<label>Workspace<br><select name='workspace_slug' required style='{_FIELD_STYLE}'>"
        f"{options}</select></label>"
        f"<button type='submit' style='{_BUTTON_STYLE}'>Approve &amp; Connect</button></form>"
        f"<p style='color:#6b7280'>Signed in as {html.escape(str(user['email']))}.</p>",
        status_code,
    )


def consent_get(request: Request) -> Response:
    """Show the consent page, or send a signed-out user to Studio sign-in and back."""
    request_id = request.query_params.get("request_id", "")
    user = services.resolve_user_session(raw_token=request.cookies.get(SESSION_COOKIE_NAME))
    if user is None:
        back = f"{CONSENT_PATH}?{urlencode({'request_id': request_id})}"
        return RedirectResponse(
            f"/studio/?{urlencode({'next': back})}", status_code=302, headers=_NO_FRAMES
        )
    csrf = request.cookies.get(CSRF_COOKIE_NAME) or secrets.token_urlsafe(24)
    response = _consent_page(request_id, csrf, user, None, 200)
    if CSRF_COOKIE_NAME not in request.cookies:
        response.set_cookie(
            CSRF_COOKIE_NAME, csrf, secure=cookie_secure(), samesite="lax", path="/"
        )
    return response


async def consent_post(request: Request) -> Response:
    """Approve for the signed-in user after a double-submit CSRF check."""
    form = await request.form()
    request_id = str(form.get("request_id") or "")
    user = await run_in_threadpool(
        services.resolve_user_session, raw_token=request.cookies.get(SESSION_COOKIE_NAME)
    )
    if user is None:
        return _page("<p>Sign in to Macy Studio, then start the connection again.</p>", 401)
    csrf = request.cookies.get(CSRF_COOKIE_NAME, "")
    sent = str(form.get("csrf_token") or "")
    if not csrf or not hmac.compare_digest(csrf.encode(), sent.encode()):
        return _page("<p>Security token expired. Reload the page and try again.</p>", 403)
    try:
        approved = await run_in_threadpool(
            services.approve_oauth_consent,
            pending_request_id=request_id,
            user_id=user["user_id"],
            workspace_slug=str(form.get("workspace_slug") or ""),
        )
    except (PermissionError, ValueError, LookupError) as exc:
        return await run_in_threadpool(_consent_page, request_id, csrf, user, str(exc), 400)
    target = construct_redirect_uri(
        approved["redirect_uri"], code=approved["code"], state=approved.get("state")
    )
    return RedirectResponse(target, status_code=302, headers=_NO_FRAMES)


CONSENT_ROUTES = [
    Route(CONSENT_PATH, endpoint=consent_get, methods=["GET"]),
    Route(CONSENT_PATH, endpoint=consent_post, methods=["POST"]),
]
