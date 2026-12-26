"""Test database settings: one setting, `*_test` databases only (H2-01, ADR-018)."""

from collections.abc import Mapping
from urllib.parse import SplitResult, urlsplit, urlunsplit

# Dev Compose credentials for the owner and retention roles (`infra/compose.yaml`, schema v1).
_ROLES = {
    "OWNER_DATABASE_URL": ("TEST_OWNER_DATABASE_URL", "owner", "secret"),
    "RETENTION_DATABASE_URL": ("TEST_RETENTION_DATABASE_URL", "retention", "retention_secret"),
}
# Reserved TLD (RFC 2606): never resolves, so an unset setting cannot reach a real server.
UNSET_URL = "postgres://app:unset@unset.invalid:5432/unset_test?sslmode=disable"


def _with_user(parts: SplitResult, user: str, password: str) -> str:
    host = parts.netloc.rpartition("@")[2]
    return urlunsplit(parts._replace(netloc=f"{user}:{password}@{host}"))


def _require_test_db(key: str, url: str) -> str:
    name = urlsplit(url).path.lstrip("/")
    if not name.endswith("_test"):
        msg = f"Refusing to run tests: {key} targets database {name!r}; the name must end in _test."
        raise ValueError(msg)
    return url


def resolve_test_db_env(environ: Mapping[str, str]) -> dict[str, str]:
    """Return every database URL the suite may use, derived from `TEST_DATABASE_URL`."""
    app_url = environ.get("TEST_DATABASE_URL", "").strip() or UNSET_URL
    parts = urlsplit(_require_test_db("TEST_DATABASE_URL", app_url))
    env = {"DATABASE_URL": app_url}
    for key, (override, user, password) in _ROLES.items():
        url = environ.get(override) or _with_user(parts, user, password)
        env[key] = _require_test_db(override, url)
    env["MIGRATION_DATABASE_URL"] = env["OWNER_DATABASE_URL"]
    worker = environ.get("PYTEST_XDIST_WORKER", "")
    if worker and app_url != UNSET_URL:
        env = {key: worker_url(url, worker) for key, url in env.items()}
    return env


def worker_url(url: str, worker: str) -> str:
    """Return the same URL on the worker's own copy: `macy_test` becomes `macy_gw0_test` (#335)."""
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path=f"{parts.path.removesuffix('_test')}_{worker}_test"))
