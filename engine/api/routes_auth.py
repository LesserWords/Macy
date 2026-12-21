"""Authentication & session endpoints for Macy Studio API (ADR-036)."""

from __future__ import annotations

import secrets
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from engine import capabilities, services
from engine.api import google_oidc
from engine.api.deps import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    cookie_secure,
    get_current_user,
    require_csrf,
)
from engine.api.errors import PlainAPIError
from engine.contracts import normalize_workspace_role
from engine.passwords import AuthError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


GOOGLE_FLOW_COOKIE = "macy_google_flow"
GOOGLE_FLOW_PATH = "/api/v1/auth/google"


def _workspaces(user_id: Any) -> list[dict[str, Any]]:
    """Accessible workspaces with roles as admin, editor, or viewer (owner -> admin)."""
    return [
        {**ws, "role": normalize_workspace_role(str(ws["role"]))}
        for ws in services.list_accessible_workspaces(user_id=user_id)
    ]


def _open_session(response: Response, user_id: Any) -> None:
    """Start a server-side session and set the HttpOnly session and CSRF cookies."""
    secure = cookie_secure()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=services.create_user_session(user_id=user_id),
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=secrets.token_urlsafe(24),
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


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

    _open_session(response, user["user_id"])
    workspaces = _workspaces(user["user_id"])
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
def logout(request: Request, response: Response) -> dict[str, bool]:
    """End the server-side session and clear session and CSRF cookies."""
    session_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if session_tok:
        services.end_user_session(raw_token=session_tok)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:  # noqa: B008
    """Return active user identity and accessible workspaces."""
    workspaces = _workspaces(user["user_id"])
    return {
        "user": {
            "user_id": str(user["user_id"]),
            "email": user["email"],
            "ui_locale": user["ui_locale"],
        },
        "workspaces": workspaces,
    }


class LocaleRequest(BaseModel):
    ui_locale: str


@router.put("/me/locale", dependencies=[Depends(require_csrf)])
def save_locale(
    body: LocaleRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, str]:
    """Save the Studio UI language for the signed-in user."""
    services.set_user_ui_locale(user_id=user["user_id"], ui_locale=body.ui_locale)
    return {"ui_locale": body.ui_locale}


@router.get("/providers")
def providers(request: Request) -> dict[str, bool]:
    """Report which sign-in methods the Studio sign-in screen shows."""
    return {"password": True, "google": request.app.state.google is not None}


def _google_config(request: Request) -> google_oidc.GoogleConfig:
    cfg: google_oidc.GoogleConfig | None = request.app.state.google
    if cfg is None:
        msg = "Google sign-in is not configured"
        raise LookupError(msg)
    return cfg


@router.get("/google/start")
def google_start(
    request: Request,
    next_url: str = Query("", alias="next"),
    invite: str = "",
    http: httpx.Client = Depends(google_oidc.http_client),  # noqa: B008
) -> RedirectResponse:
    """Send the browser to Google with state, nonce, and PKCE (ADR-040, M15-05)."""
    url, flow = google_oidc.start(_google_config(request), http, next_url, invite)
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        GOOGLE_FLOW_COOKIE,
        flow,
        max_age=600,
        httponly=True,
        secure=cookie_secure(),
        samesite="lax",
        path=GOOGLE_FLOW_PATH,
    )
    return response


@router.get("/google/callback")
def google_callback(
    request: Request,
    code: str = "",
    state: str = "",
    http: httpx.Client = Depends(google_oidc.http_client),  # noqa: B008
) -> RedirectResponse:
    """Verify the Google ID token; redeem a carried invite; open a session for the user."""
    cfg = _google_config(request)
    error = "google_failed"
    try:
        email, next_url, invite = google_oidc.finish(
            cfg, http, cookie=request.cookies.get(GOOGLE_FLOW_COOKIE, ""), code=code, state=state
        )
        error = "invite_failed"
        if invite:  # Google verified the email, so it proves the invitee (H1-01).
            services.accept_workspace_invite(token=invite, email=email, authenticated_email=email)
        user = services.get_user_by_email(email=email)
        error = "google_no_account" if user is None else ""
    except (*google_oidc.FLOW_ERRORS, PermissionError):
        user = None
    response = RedirectResponse(
        f"/?login_error={error}" if user is None else next_url, status_code=302
    )
    if user is not None:
        _open_session(response, user["user_id"])
    response.delete_cookie(GOOGLE_FLOW_COOKIE, path=GOOGLE_FLOW_PATH)
    return response


class InviteRequest(BaseModel):
    """Invite token from a `?invite=` link; a password for a signed-out invitee."""

    token: str
    password: str | None = None


@router.post("/invite")
def inspect_invite(payload: InviteRequest) -> dict[str, Any]:
    """Show the workspace, email, and role of a pending invite."""
    info = services.inspect_workspace_invite(token=payload.token)
    return {k: info[k] for k in ("workspace_name", "email", "role", "expires_at")}


@router.post("/invite/accept")
def accept_invite(payload: InviteRequest, request: Request, response: Response) -> dict[str, Any]:
    """Redeem an invite with the H1-01 rules, then sign the invitee in."""
    current = services.resolve_user_session(raw_token=request.cookies.get(SESSION_COOKIE_NAME))
    if current is not None:
        require_csrf(request)
    elif not payload.password:
        msg = "Type your password, or choose one if you are new to Macy."
        raise ValueError(msg)
    invite = services.inspect_workspace_invite(token=payload.token)
    result = services.accept_workspace_invite(
        token=payload.token,
        email=invite["email"],
        password=payload.password,
        authenticated_email=current["email"] if current else None,
    )
    user_id = result["user"]["user_id"]
    if current is None or str(current["user_id"]) != str(user_id):
        _open_session(response, user_id)
    return {"ok": True, "workspace_id": result["workspace_id"], "workspaces": _workspaces(user_id)}


class SetupRequest(BaseModel):
    """First-boot wizard answers (ADR-031)."""

    email: str
    password: str = Field(min_length=1)
    workspace_name: str
    workspace_slug: str
    enabled_capabilities: list[str] | None = None
    preset_name: str = "pocket_free"
    llm_base_url: str = ""
    free_local: bool = False
    api_key: str = ""
    site_url: str = ""


@router.get("/setup")
def setup_status() -> dict[str, Any]:
    """Report whether first-boot setup is needed, with the presets and capabilities."""
    return {
        "needed": services.needs_first_boot_wizard(),
        "presets": services.list_integration_presets(),
        "capabilities": [
            {
                "slug": cap.slug,
                "always_enabled": cap.always_enabled,
                "default_enabled": cap.default_enabled,
            }
            for cap in capabilities.discover_capabilities().values()
        ],
    }


# LLM plugins whose settings take `free_local` (`engine/integrations/openai_compat.py`, #197).
_FREE_LOCAL_LLMS = frozenset({"ollama", "openai_compat"})


def _preset_llm(preset_name: str) -> str | None:
    name = preset_name.strip().lower()  # as `presets.get_preset` reads it
    presets = services.list_integration_presets()
    return next((p["ports"].get("llm") for p in presets if p["name"] == name), None)


@router.post("/setup")
def setup(payload: SetupRequest, response: Response) -> dict[str, Any]:
    """Create the first admin and workspace on an empty database, then sign the admin in."""
    llm: dict[str, Any] = {}
    settings: dict[str, Any] = {}
    if payload.llm_base_url.strip():
        settings["base_url"] = payload.llm_base_url.strip()
    if payload.free_local and _preset_llm(payload.preset_name) in _FREE_LOCAL_LLMS:
        settings["free_local"] = True
    if settings:
        llm["settings"] = settings
    if payload.api_key.strip():
        llm["secrets"] = {"api_key": payload.api_key.strip()}
    boot = services.bootstrap_onboarding(
        email=payload.email,
        password=payload.password,
        workspace_slug=payload.workspace_slug,
        workspace_name=payload.workspace_name,
        enabled_capabilities=payload.enabled_capabilities,
        preset_name=payload.preset_name,
        port_overrides={"llm": llm} if llm else None,
    )
    ws_id, user_id = boot["workspace"]["workspace_id"], boot["user"]["user_id"]
    result: dict[str, Any] = {"ok": True, "workspace_id": ws_id}
    if payload.site_url.strip():
        try:
            services.autoseed_from_url(
                workspace_id=ws_id, user_id=user_id, site_url=payload.site_url.strip()
            )
        except Exception as exc:  # noqa: BLE001 - setup stands without the seed
            result["seed_error"] = str(exc)
    _open_session(response, user_id)
    return result
