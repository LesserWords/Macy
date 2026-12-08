from pathlib import Path
from typing import Any

import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "public-suite.yml"


def _steps() -> list[dict[str, Any]]:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps: list[dict[str, Any]] = workflow["jobs"]["public-suite"]["steps"]
    return steps


def test_harness_steps_skip_without_openrouter_key() -> None:
    harness = [s for s in _steps() if "claim_benchmark.harness" in s.get("run", "")]
    assert harness
    for step in harness:
        assert "env.OPENROUTER_API_KEY != ''" in step.get("if", ""), step["name"]


def test_missing_openrouter_key_is_reported_not_failed() -> None:
    notices = [s for s in _steps() if s.get("if") == "env.OPENROUTER_API_KEY == ''"]
    assert len(notices) == 1
    assert "::notice" in notices[0]["run"]
