"""Tests for M7-02 D2 local PBKDF2-HMAC-SHA256 admin auth and automatic OIDC switch."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest


def test_pbkdf2_password_hashing_and_verification() -> None:
    """D2: Password hashing uses PBKDF2-HMAC-SHA256 (600,000 iterations) and constant-time check."""
    from engine.passwords import hash_password, verify_password

    encoded = hash_password("correct-horse-battery-staple")
    assert encoded.startswith("pbkdf2_sha256$600000$")
    assert verify_password("correct-horse-battery-staple", encoded) is True
    assert verify_password("wrong-password", encoded) is False
    assert verify_password("anything", None) is False
    assert verify_password("anything", "malformed-hash") is False

    with pytest.raises(ValueError, match="Password"):
        hash_password("   ")


def test_local_auth_service_and_rate_limiting(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D2: Local auth verifies DB PBKDF2 hash and enforces the 5/15m lockout."""
    from engine import db, passwords, services

    passwords.reset_local_login_rate_limits()
    email = f"local-admin-{uuid.uuid4().hex[:8]}@example.com"
    slug = f"ws-local-{uuid.uuid4().hex[:8]}"
    services.create_workspace(db_conn, slug=slug, name="Local Auth WS")
    owner = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)
    user_id = owner["user"]["user_id"]

    strong_pw = "strong-password-123"
    wrong_pw = "wrong-password"
    second_pw = "second-password-123"

    services.set_local_password(db_conn, user_id=user_id, password=strong_pw)

    # Wrong password increments failure counter up to 5 attempts, then locks out
    for _ in range(5):
        with pytest.raises(passwords.AuthError, match="Invalid email or password"):
            services.authenticate_local_user(db_conn, email=email, password=wrong_pw)

    with pytest.raises(passwords.RateLimitExceededError, match="Too many failed login attempts"):
        services.authenticate_local_user(db_conn, email=email, password=strong_pw)

    # Clearing rate limit allows valid login and sets session state email
    passwords.reset_local_login_rate_limits()
    authed = services.authenticate_local_user(db_conn, email=email, password=strong_pw)
    assert authed["user_id"] == user_id
    assert authed["email"] == email

    # Unknown user also fails cleanly
    with pytest.raises(passwords.AuthError, match="Invalid email or password"):
        services.authenticate_local_user(db_conn, email="nobody@example.com", password=strong_pw)

    # Verify DB row directly has password_hash populated
    row = db.get_user_auth_by_email(db_conn, email=email)
    assert row is not None
    assert str(row["password_hash"]).startswith("pbkdf2_sha256$600000$")

    # Managed-connection wrappers (conn=None) and invalid hash decoding edge cases
    assert services.set_local_password(user_id=user_id, password=second_pw) is True
    assert services.authenticate_local_user(email=email, password=second_pw)["user_id"] == user_id
    assert passwords.verify_password("x", "pbkdf2_sha256$notanint$a$b") is False
