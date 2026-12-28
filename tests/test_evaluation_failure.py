"""A failed evaluation returns the draft to `draft` so it can be evaluated again (F14, ADR-002)."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Any

import psycopg
import pytest

from engine import db, events, services
from engine.integrations.fakes import FakeLLM
from tests.test_evaluator import _seed_draft_bundle


class _FailsOnceLLM(FakeLLM):
    """FakeLLM that runs `fail` once, on the first call for `stage` (None: any call)."""

    def __init__(self, fail: Callable[[], None], stage: str | None = None) -> None:
        super().__init__()
        self.fail = fail
        self.stage = stage
        self.failed = False

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        name = getattr(schema, "__name__", "")
        if not self.failed and self.stage in (None, name):
            self.failed = True
            self.fail()
        return super().complete(prompt, schema)


def _service_down() -> None:
    raise ConnectionError("AI service is down")


def _ctrl_c() -> None:
    raise KeyboardInterrupt


def _seed(db_conn: psycopg.Connection[Any]) -> dict[str, Any]:
    ctx = _seed_draft_bundle(db_conn)
    return {
        "workspace_id": ctx["workspace_id"],
        "user_id": ctx["user_id"],
        "draft_id": uuid.UUID(str(ctx["draft_row"]["id"])),
    }


def _status(db_conn: psycopg.Connection[Any], ids: dict[str, Any]) -> str:
    row = db.get_draft(db_conn, workspace_id=ids["workspace_id"], draft_id=ids["draft_id"])
    assert row is not None
    return str(row["status"])


@pytest.mark.parametrize(
    ("fail", "stage", "error"),
    [
        (_service_down, None, ConnectionError),
        (_service_down, "ReviewReport", ConnectionError),
        (_ctrl_c, None, KeyboardInterrupt),
    ],
    ids=["ai call", "review", "ctrl-c"],
)
def test_draft_can_be_evaluated_again_after_a_failure(
    db_conn: psycopg.Connection[Any],
    fail: Callable[[], None],
    stage: str | None,
    error: type[BaseException],
) -> None:
    ids = _seed(db_conn)
    llm = _FailsOnceLLM(fail, stage)

    with pytest.raises(error):
        services.evaluate_draft(db_conn, **ids, llm_adapter=llm)

    assert _status(db_conn, ids) == "draft"
    outcome = services.evaluate_draft(db_conn, **ids, llm_adapter=llm)
    assert outcome["draft"]["status"] == "pass"


def test_failure_after_the_final_status_keeps_the_result(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = _seed(db_conn)

    def broken_emit(*_: Any, **__: Any) -> None:
        raise ConnectionError("event not stored")

    monkeypatch.setattr(events, "emit", broken_emit)

    with pytest.raises(ConnectionError, match="event not stored"):
        services.evaluate_draft(db_conn, **ids, offline=True)

    assert _status(db_conn, ids) == "pass"


def test_lost_database_connection_keeps_the_first_error_and_logs_the_draft(
    db_conn: psycopg.Connection[Any], caplog: pytest.LogCaptureFixture
) -> None:
    ids = _seed(db_conn)

    with db.get_connection() as conn, caplog.at_level(logging.WARNING):

        def lose_connection() -> None:
            conn.close()
            _service_down()

        with pytest.raises(ConnectionError, match="AI service is down"):
            services.evaluate_draft(conn, **ids, llm_adapter=_FailsOnceLLM(lose_connection))

    messages = [r.getMessage() for r in caplog.records if r.name == "engine.quality.evaluate"]
    assert messages == [f"Draft {ids['draft_id']} stays in 'evaluating': the move back failed"]
