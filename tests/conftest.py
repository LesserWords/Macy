import os
from collections.abc import Generator
from typing import Any
from urllib.parse import urlsplit

import psycopg
import pytest
from hypothesis import HealthCheck, settings
from psycopg import sql

from engine import db
from scripts.red_evidence import GIT_LOCATION_VARS
from tests.dbenv import UNSET_URL, resolve_test_db_env, worker_url

settings.register_profile(
    "ci",
    derandomize=True,
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.getenv("HYPOTHESIS_PROFILE", "ci"))

# H2-01: export every database URL before test modules read the environment.
try:
    _DB_ENV_ERROR = ""
    os.environ.update(resolve_test_db_env(os.environ))
except ValueError as exc:
    _DB_ENV_ERROR = str(exc)
    os.environ.update(resolve_test_db_env({}))
TEST_DATABASE_URL = os.environ["DATABASE_URL"]


def pytest_configure(config: pytest.Config) -> None:
    del config
    if _DB_ENV_ERROR:
        raise pytest.UsageError(_DB_ENV_ERROR)


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: Any) -> None:
    """`pytest -n`: give each worker its own fresh copy of the migrated test database (#335)."""
    if TEST_DATABASE_URL == UNSET_URL:
        return
    owner_url = os.environ["OWNER_DATABASE_URL"]
    template, copy = (
        sql.Identifier(urlsplit(url).path.lstrip("/"))
        for url in (owner_url, worker_url(owner_url, node.gateway.id))
    )
    server = urlsplit(owner_url)._replace(path="/postgres").geturl()
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(copy))
        conn.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(copy, template))


@pytest.fixture(autouse=True)
def _no_exported_git_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test's git (also run in-process by scripts) must act on the test's own repository."""
    for name in GIT_LOCATION_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _fresh_llm_plugin_cache() -> Generator[None, None, None]:
    """A test that patches the registry must not leave its plugins in the llm cache."""
    from engine.llm import _llm_plugin_classes

    _llm_plugin_classes.cache_clear()
    yield
    _llm_plugin_classes.cache_clear()


@pytest.fixture
def db_conn() -> Generator[psycopg.Connection[Any], None, None]:
    if TEST_DATABASE_URL == UNSET_URL:
        pytest.fail(
            "Set TEST_DATABASE_URL to a migrated *_test database "
            "(docs/guides/developer-guide.md#running-specific-test-suites)."
        )
    conn = db.get_connection(TEST_DATABASE_URL)
    yield conn
    conn.close()


@pytest.fixture(autouse=True)
def _fresh_host_lookups() -> None:
    """Tests fake DNS per test; never reuse another test's cached answer (#151)."""
    from engine import safe_http

    safe_http._lookup_cache.clear()
    safe_http._lookup_pending.clear()
