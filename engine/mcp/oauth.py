"""OAuth 2.1 + PKCE + RFC 9728 + Safe RFC 7591 provider (ADR-038).

The Studio API serves the authorization server; MCP is the resource server only (ADR-040).
"""

from __future__ import annotations

import html
import ipaddress
import uuid
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode, urlparse

from mcp.server.auth.handlers.metadata import MetadataHandler
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.routes import (
    build_metadata,
    build_resource_metadata_url,
    cors_middleware,
    create_auth_routes,
    create_protected_resource_routes,
    validate_issuer_url,
)
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyHttpUrl, AnyUrl
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Route

from engine import services

_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class MacyAuthorizationCode(AuthorizationCode):
    """Authorization code bound to a persisted workspace grant."""

    grant_id: uuid.UUID
    workspace_id: uuid.UUID


class MacyRefreshToken(RefreshToken):
    """Refresh token bound to a persisted workspace grant."""

    grant_id: uuid.UUID
    workspace_id: uuid.UUID


def _is_forbidden_ip_literal(hostname: str) -> bool:
    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        return False
    if ip.is_loopback:
        return False
    return (
        ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified
    )


def validate_redirect_uri(uri: str) -> None:
    """Allow only HTTPS public hosts or HTTP loopback redirect URIs (RFC 7591 safety)."""
    parsed = urlparse(uri)
    scheme = (parsed.scheme or "").lower()
    hostname = (parsed.hostname or "").lower()
    if scheme not in ("https", "http") or not hostname:
        raise RegistrationError(
            error="invalid_redirect_uri",
            error_description="Redirect URI must use https:// or http://localhost",
        )
    if scheme == "http" and hostname not in _LOOPBACK_HOSTS:
        raise RegistrationError(
            error="invalid_redirect_uri",
            error_description="Plain http:// redirect URIs are restricted to loopback hosts",
        )
    if _is_forbidden_ip_literal(hostname):
        raise RegistrationError(
            error="invalid_redirect_uri",
            error_description="Private, link-local, or reserved IP redirect URIs are forbidden",
        )


def _client_info_from_row(row: dict[str, Any]) -> OAuthClientInformationFull:
    return OAuthClientInformationFull(
        client_id=str(row["client_id"]),
        client_name=str(row["client_name"]),
        redirect_uris=[AnyUrl(str(u)) for u in (row.get("redirect_uris") or [])],
        grant_types=list(row.get("grant_types") or ["authorization_code", "refresh_token"]),
        response_types=list(row.get("response_types") or ["code"]),
        token_endpoint_auth_method=str(row.get("token_endpoint_auth_method") or "none"),
        scope=row.get("scope"),
    )


class MacyOAuthProvider(
    OAuthAuthorizationServerProvider[MacyAuthorizationCode, MacyRefreshToken, AccessToken]
):
    """PostgreSQL-backed OAuth 2.1 Authorization Server provider for Macy MCP."""

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        row = services.get_oauth_client(client_id=client_id)
        return None if row is None else _client_info_from_row(row)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        uris = [str(u) for u in (client_info.redirect_uris or [])]
        if not uris:
            raise RegistrationError(
                error="invalid_redirect_uri",
                error_description="At least one redirect_uri is required",
            )
        for uri in uris:
            validate_redirect_uri(uri)
        services.register_oauth_client(
            client_id=client_info.client_id,
            client_secret=client_info.client_secret,
            client_name=client_info.client_name or "MCP Client",
            redirect_uris=uris,
            grant_types=list(client_info.grant_types or ["authorization_code", "refresh_token"]),
            response_types=list(client_info.response_types or ["code"]),
            token_endpoint_auth_method=client_info.token_endpoint_auth_method or "none",
            scope=client_info.scope,
            metadata={},
        )

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        assert client.client_id is not None  # noqa: S101
        pending_id = services.create_oauth_pending_request(
            client_id=client.client_id,
            redirect_uri=str(params.redirect_uri),
            code_challenge=params.code_challenge,
            state=params.state,
            scopes=list(params.scopes or ["mcp:tools"]),
            resource=params.resource,
        )
        return f"/oauth/consent?{urlencode({'request_id': pending_id})}"

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> MacyAuthorizationCode | None:
        row = services.load_oauth_authorization_code(
            client_id=client.client_id, code=authorization_code
        )
        if row is None:
            return None
        return MacyAuthorizationCode(
            code=authorization_code,
            scopes=list(row.get("scopes") or ["mcp:tools"]),
            expires_at=float(row["code_expires_at"].timestamp()),
            client_id=str(row["client_id"]),
            code_challenge=str(row["code_challenge"]),
            redirect_uri=AnyUrl(str(row["redirect_uri"])),
            redirect_uri_provided_explicitly=True,
            resource=row.get("resource"),
            subject=str(row["user_id"]),
            grant_id=uuid.UUID(str(row["id"])),
            workspace_id=uuid.UUID(str(row["workspace_id"])),
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: MacyAuthorizationCode
    ) -> OAuthToken:
        try:
            issued = services.exchange_oauth_authorization_code(
                workspace_id=authorization_code.workspace_id,
                grant_id=authorization_code.grant_id,
                scopes=list(authorization_code.scopes),
            )
        except ValueError as exc:
            raise TokenError(error="invalid_grant", error_description=str(exc)) from exc
        return OAuthToken(
            access_token=str(issued["access_token"]),
            token_type="Bearer",  # noqa: S106
            expires_in=int(issued["expires_in"]),
            refresh_token=str(issued["refresh_token"]),
            scope=" ".join(issued["scopes"]),
        )

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> MacyRefreshToken | None:
        row = services.load_oauth_refresh_token(
            client_id=client.client_id, refresh_token=refresh_token
        )
        if row is None:
            return None
        return MacyRefreshToken(
            token=refresh_token,
            client_id=str(row["client_id"]),
            scopes=list(row.get("scopes") or ["mcp:tools"]),
            expires_at=int(row["refresh_expires_at"].timestamp()),
            subject=str(row["user_id"]),
            grant_id=uuid.UUID(str(row["id"])),
            workspace_id=uuid.UUID(str(row["workspace_id"])),
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: MacyRefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        target_scopes = scopes or list(refresh_token.scopes)
        try:
            rotated = services.exchange_oauth_refresh_token(
                workspace_id=refresh_token.workspace_id,
                grant_id=refresh_token.grant_id,
                old_refresh_token=refresh_token.token,
                scopes=target_scopes,
            )
        except ValueError as exc:
            raise TokenError(error="invalid_grant", error_description=str(exc)) from exc
        return OAuthToken(
            access_token=str(rotated["access_token"]),
            token_type="Bearer",  # noqa: S106
            expires_in=int(rotated["expires_in"]),
            refresh_token=str(rotated["refresh_token"]),
            scope=" ".join(rotated["scopes"]),
        )

    async def load_access_token(self, token: str) -> AccessToken | None:
        verified = services.verify_oauth_access_token(raw_token=token)
        if verified is None:
            return None
        return AccessToken(
            token=token,
            client_id=str(verified["client_id"]),
            scopes=list(verified.get("scopes") or ["mcp:tools"]),
            expires_at=int(verified["expires_at"]),
            subject=str(verified["user_id"]),
            claims={
                "email": verified["email"],
                "workspace_id": str(verified["workspace_id"]),
                "role": verified["role"],
            },
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        services.revoke_oauth_token(raw_token=token.token)


def _render_consent_html(request_id: str, error: str | None = None) -> str:
    safe_id = html.escape(request_id)
    err_html = f"<p style='color:#b91c1c'>{html.escape(error)}</p>" if error else ""
    return (
        "<!doctype html><html><body style='font-family:sans-serif;max-width:420px;"
        "margin:48px auto;padding:24px;border:1px solid #e5e7eb;border-radius:12px'>"
        "<h2>Authorize Macy AI Connector</h2>"
        f"{err_html}"
        "<form method='post' action='/oauth/consent'>"
        f"<input type='hidden' name='request_id' value='{safe_id}'/>"
        "<label>Email<br><input name='email' type='email' required "
        "style='width:100%;padding:8px;margin:6px 0 12px'/></label>"
        "<label>Password<br><input name='password' type='password' required "
        "style='width:100%;padding:8px;margin:6px 0 12px'/></label>"
        "<label>Workspace Slug<br><input name='workspace_slug' type='text' required "
        "style='width:100%;padding:8px;margin:6px 0 16px'/></label>"
        "<button type='submit' style='width:100%;padding:10px;background:#111827;"
        "color:#fff;border:none;border-radius:8px;cursor:pointer'>Approve &amp; Connect</button>"
        "</form></body></html>"
    )


async def _consent_get(request: Request) -> Response:
    request_id = str(request.query_params.get("request_id") or "")
    return HTMLResponse(_render_consent_html(request_id))


async def _consent_post(request: Request) -> Response:
    form = await request.form()
    request_id = str(form.get("request_id") or "")
    email = str(form.get("email") or "")
    password = str(form.get("password") or "")
    workspace_slug = str(form.get("workspace_slug") or "")
    try:
        approved = services.approve_oauth_consent(
            pending_request_id=request_id,
            email=email,
            password=password,
            workspace_slug=workspace_slug,
        )
    except (PermissionError, ValueError) as exc:
        return HTMLResponse(_render_consent_html(request_id, str(exc)), status_code=400)
    target = construct_redirect_uri(
        approved["redirect_uri"],
        code=approved["code"],
        state=approved.get("state"),
    )
    return RedirectResponse(url=target, status_code=302)


OAUTH_PREFIX = "/oauth"
_SCOPES = ["mcp:tools"]


def resolve_issuer(env: Mapping[str, str]) -> str | None:
    """Return the OAuth issuer: `MCP_PUBLIC_URL`, else `https://$DOMAIN`, else None (ADR-041 §5).

    None means no public HTTPS origin: MCP accepts personal access tokens only.
    """
    raw = (env.get("MCP_PUBLIC_URL") or "").strip()
    domain = (env.get("DOMAIN") or "").strip()
    if not raw and not domain:
        return None
    issuer = (raw or f"https://{domain}").rstrip("/")
    validate_issuer_url(AnyHttpUrl(issuer))  # ValueError unless HTTPS (loopback http allowed)
    return issuer


def build_authorization_server_routes(issuer: str) -> list[Route]:
    """Build RFC 8414 metadata, RFC 7591 DCR, OAuth 2.1, and consent routes under `/oauth`."""
    registration = ClientRegistrationOptions(
        enabled=True, valid_scopes=_SCOPES, default_scopes=_SCOPES
    )
    revocation = RevocationOptions(enabled=True)
    sdk_routes = create_auth_routes(
        provider=MacyOAuthProvider(),
        issuer_url=AnyHttpUrl(issuer),
        client_registration_options=registration,
        revocation_options=revocation,
    )
    # The SDK puts endpoints at the issuer root; Caddy sends only /oauth/* to Studio (ADR-041).
    metadata = build_metadata(AnyHttpUrl(issuer + OAUTH_PREFIX), None, registration, revocation)
    metadata.issuer = AnyHttpUrl(issuer)
    metadata_path = "/.well-known/oauth-authorization-server"
    return [
        Route(
            metadata_path,
            endpoint=cors_middleware(MetadataHandler(metadata).handle, ["GET", "OPTIONS"]),
            methods=["GET", "OPTIONS"],
        ),
        *(
            Route(OAUTH_PREFIX + r.path, endpoint=r.endpoint, methods=r.methods)
            for r in sdk_routes
            if isinstance(r, Route) and r.path != metadata_path
        ),
        Route(f"{OAUTH_PREFIX}/consent", endpoint=_consent_get, methods=["GET"]),
        Route(f"{OAUTH_PREFIX}/consent", endpoint=_consent_post, methods=["POST"]),
    ]


def build_protected_resource_routes(issuer: str) -> tuple[list[Route], str]:
    """Build RFC 9728 metadata naming the Studio issuer; return routes and the metadata URL."""
    resource_url = AnyHttpUrl(f"{issuer}/mcp")
    prm_routes = create_protected_resource_routes(
        resource_url=resource_url,
        authorization_servers=[AnyHttpUrl(issuer)],
        scopes_supported=_SCOPES,
        resource_name="Macy Content Intelligence MCP",
    )
    if prm_routes and prm_routes[0].path != "/.well-known/oauth-protected-resource":
        prm_routes = [
            *prm_routes,
            Route(
                "/.well-known/oauth-protected-resource",
                endpoint=prm_routes[0].endpoint,
                methods=["GET", "HEAD", "OPTIONS"],
            ),
        ]
    return prm_routes, str(build_resource_metadata_url(resource_url))
