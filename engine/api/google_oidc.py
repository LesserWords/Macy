"""Google OpenID Connect sign-in for the Studio API (ADR-040, M15-05)."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet

from engine.mcp.oauth import resolve_issuer

CALLBACK_PATH = "/api/v1/auth/google/callback"
DEFAULT_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"
_CONSENT_NEXT = re.compile(r"^/oauth/consent\?request_id=[\w-]+$")
FLOW_ERRORS = (KeyError, TypeError, ValueError, RecursionError, httpx.HTTPError, JoseError)


@dataclass(frozen=True)
class GoogleConfig:
    """Google client settings; present only when the Studio has a public origin."""

    client_id: str
    client_secret: str
    metadata_url: str
    redirect_uri: str


def load_google_config(env: Mapping[str, str]) -> GoogleConfig | None:
    """Return Google settings, or None when a client ID, secret, or public origin is missing."""
    client_id = env.get("GOOGLE_CLIENT_ID", "").strip()
    client_secret = env.get("GOOGLE_CLIENT_SECRET", "").strip()
    origin = resolve_issuer(env)
    if not (client_id and client_secret and origin):
        return None
    metadata_url = env.get("GOOGLE_SERVER_METADATA_URL", "").strip() or DEFAULT_METADATA_URL
    return GoogleConfig(client_id, client_secret, metadata_url, origin + CALLBACK_PATH)


def http_client() -> Iterator[httpx.Client]:
    """FastAPI dependency: outbound HTTPS client for Google (tests override it)."""
    with httpx.Client(timeout=10) as client:
        yield client


def _safe_next(next_url: str) -> str:
    return next_url if _CONSENT_NEXT.match(next_url) else "/"


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _metadata(cfg: GoogleConfig, http: httpx.Client) -> dict[str, Any]:
    resp = http.get(cfg.metadata_url)
    resp.raise_for_status()
    return dict(resp.json())


def start(
    cfg: GoogleConfig, http: httpx.Client, next_url: str, invite: str = ""
) -> tuple[str, str]:
    """Return the Google authorization URL and the flow cookie value."""
    flow = {
        "state": secrets.token_urlsafe(24),
        "nonce": secrets.token_urlsafe(24),
        "verifier": secrets.token_urlsafe(48),
        "next": _safe_next(next_url),
        "invite": invite,
    }
    query = urlencode(
        {
            "response_type": "code",
            "client_id": cfg.client_id,
            "redirect_uri": cfg.redirect_uri,
            "scope": "openid email",
            "state": flow["state"],
            "nonce": flow["nonce"],
            "code_challenge": _challenge(flow["verifier"]),
            "code_challenge_method": "S256",
        }
    )
    cookie = base64.urlsafe_b64encode(json.dumps(flow).encode()).decode()
    return f"{_metadata(cfg, http)['authorization_endpoint']}?{query}", cookie


def finish(
    cfg: GoogleConfig, http: httpx.Client, *, cookie: str, code: str, state: str
) -> tuple[str, str, str]:
    """Check the flow and the ID token; return the verified email, `next` path, and invite.

    Raises one of `FLOW_ERRORS` for any failed check.
    """
    flow = json.loads(base64.urlsafe_b64decode(cookie))
    if not code or not secrets.compare_digest(state, flow["state"]):
        msg = "Google sign-in state mismatch"
        raise ValueError(msg)
    meta = _metadata(cfg, http)
    token_resp = http.post(
        meta["token_endpoint"],
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": cfg.redirect_uri,
            "client_id": cfg.client_id,
            "client_secret": cfg.client_secret,
            "code_verifier": flow["verifier"],
        },
    )
    token_resp.raise_for_status()
    jwks_resp = http.get(meta["jwks_uri"])
    jwks_resp.raise_for_status()
    token = jwt.decode(
        token_resp.json()["id_token"], KeySet.import_key_set(jwks_resp.json()), algorithms=["RS256"]
    )
    jwt.JWTClaimsRegistry(
        iss={"essential": True, "values": [meta["issuer"], "accounts.google.com"]},
        aud={"essential": True, "value": cfg.client_id},
        nonce={"essential": True, "value": flow["nonce"]},
        exp={"essential": True},
        email={"essential": True},
    ).validate(token.claims)
    if token.claims.get("email_verified") is not True:
        msg = "Google email is not verified"
        raise ValueError(msg)
    next_url = str(flow["next"])
    email = str(token.claims["email"]).strip().lower()
    return email, _safe_next(next_url), str(flow.get("invite") or "")
