"""H2-01 Red->Green tests: the suite uses only an explicit *_test database (ADR-018, #43)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.dbenv import resolve_test_db_env

TESTS_DIR = Path(__file__).resolve().parent
# Built from parts so this file does not match its own scan.
DEV_DB_ADDRESSES = ("localhost" + ":5432", "127.0.0.1" + ":5432")
APP_URL = "postgres://app:app_secret@db.example:6543/macy_test?sslmode=disable"


def test_no_test_file_hardcodes_the_developer_database() -> None:
    """Slice 2: Every fixture and helper reads the exported test URLs."""
    offenders = sorted(
        str(path.relative_to(TESTS_DIR))
        for path in TESTS_DIR.rglob("*.py")
        if any(addr in path.read_text(encoding="utf-8") for addr in DEV_DB_ADDRESSES)
    )
    assert offenders == []


def test_resolver_derives_every_role_url_from_one_setting() -> None:
    """Slice 1: One setting drives app, owner, retention, and migration URLs."""
    env = resolve_test_db_env({"TEST_DATABASE_URL": APP_URL})
    assert env["DATABASE_URL"] == APP_URL
    assert env["OWNER_DATABASE_URL"].startswith("postgres://owner:")
    assert env["OWNER_DATABASE_URL"].endswith("@db.example:6543/macy_test?sslmode=disable")
    assert env["RETENTION_DATABASE_URL"].startswith("postgres://retention:")
    assert env["RETENTION_DATABASE_URL"].endswith("@db.example:6543/macy_test?sslmode=disable")
    assert env["MIGRATION_DATABASE_URL"] == env["OWNER_DATABASE_URL"]

    owner = "postgres://root:pw@other.example:5555/ci_test"
    overridden = resolve_test_db_env(
        {"TEST_DATABASE_URL": APP_URL, "TEST_OWNER_DATABASE_URL": owner}
    )
    assert overridden["OWNER_DATABASE_URL"] == owner


def test_each_parallel_worker_has_its_own_database() -> None:
    """#335: with `pytest -n` every role URL names the worker's copy, still a `*_test` database."""
    env = resolve_test_db_env({"TEST_DATABASE_URL": APP_URL, "PYTEST_XDIST_WORKER": "gw3"})
    assert {key: url.partition("@")[2] for key, url in env.items()} == dict.fromkeys(
        (
            "DATABASE_URL",
            "OWNER_DATABASE_URL",
            "RETENTION_DATABASE_URL",
            "MIGRATION_DATABASE_URL",
        ),
        "db.example:6543/macy_gw3_test?sslmode=disable",
    )


@pytest.mark.parametrize(
    "environ",
    [
        {"TEST_DATABASE_URL": "postgres://app:x@h:1/macy?sslmode=disable"},
        {"TEST_DATABASE_URL": APP_URL, "TEST_RETENTION_DATABASE_URL": "postgres://r:x@h:1/macy"},
    ],
)
def test_resolver_refuses_databases_not_named_test(environ: dict[str, str]) -> None:
    """Slice 1: A non-test database name stops the run."""
    with pytest.raises(ValueError, match="_test"):
        resolve_test_db_env(environ)


def test_unset_setting_points_every_url_at_an_unreachable_test_address() -> None:
    """Slice 1: Unset never falls back to a developer database."""
    env = resolve_test_db_env({"DATABASE_URL": "postgres://app:x@localhost/macy"})
    for key in ("DATABASE_URL", "OWNER_DATABASE_URL", "RETENTION_DATABASE_URL"):
        assert ".invalid" in env[key], key
        assert env[key].split("?")[0].endswith("_test"), key


def test_session_stops_before_collection_on_a_non_test_database() -> None:
    """Slice 3: pytest_configure applies the guard before any test module runs."""
    child_env = {k: v for k, v in os.environ.items() if not k.startswith("TEST_")}
    child_env["TEST_DATABASE_URL"] = "postgres://app:x@127.0.0.1:1/macy?sslmode=disable"
    child_env.pop("PYTEST_ADDOPTS", None)
    result = subprocess.run(  # noqa: S603 - fixed argv, test-only
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "--no-cov",
            "-p",
            "no:cacheprovider",
            str(Path(__file__).resolve()),
        ],
        cwd=TESTS_DIR.parent,
        env=child_env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode != 0
    assert "_test" in result.stdout + result.stderr
