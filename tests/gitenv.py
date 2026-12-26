"""Environment for git run by tests: an exported repository location must not apply."""

from __future__ import annotations

import os


def without_git_env() -> dict[str, str]:
    """A copy of the environment with every `GIT_*` variable dropped."""
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
