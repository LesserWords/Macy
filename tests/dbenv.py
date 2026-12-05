"""Test database settings (H2-01)."""

from collections.abc import Mapping


def resolve_test_db_env(environ: Mapping[str, str]) -> dict[str, str]:
    raise NotImplementedError
