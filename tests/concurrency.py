"""Interleave a second writer, on its own connection, into a first write (#283, #287)."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from typing import Any

import psycopg
import pytest

from engine import db, services
from tests.conftest import TEST_DATABASE_URL

WAIT_SECONDS = 1
FINISH_SECONDS = 10


class SecondWriter:
    """Runs `writer` on a new connection in a thread; keeps the error it raised."""

    def __init__(self, writer: Callable[[psycopg.Connection[Any]], object]) -> None:
        self._writer = writer
        self._thread = threading.Thread(target=self._run)
        self.started = False
        self.blocked = False
        self.error: BaseException | None = None

    def _run(self) -> None:
        try:
            with db.get_connection(TEST_DATABASE_URL) as other:
                self._writer(other)
        except BaseException as exc:  # noqa: BLE001
            self.error = exc

    def start_and_wait(self) -> None:
        """Start the writer; wait one second. A blocked writer is still alive afterwards."""
        self.started = True
        self._thread.start()
        self._thread.join(timeout=WAIT_SECONDS)
        self.blocked = self._thread.is_alive()

    def finish(self) -> BaseException | None:
        """Wait for the writer; return the exception it raised, if any."""
        self._thread.join(timeout=FINISH_SECONDS)
        assert not self._thread.is_alive(), "the second writer never finished"
        return self.error


def after_first_read(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    main_conn: psycopg.Connection[Any],
    writer: Callable[[psycopg.Connection[Any]], object],
) -> SecondWriter:
    """Start `writer` once the first `db.<name>` call on `main_conn` has returned."""
    original = getattr(db, name)
    second = SecondWriter(writer)

    def wrapper(conn: psycopg.Connection[Any], *args: Any, **kwargs: Any) -> Any:
        result = original(conn, *args, **kwargs)
        if conn is main_conn and not second.started:
            second.start_and_wait()
        return result

    monkeypatch.setattr(db, name, wrapper)
    return second


def make_workspace(conn: psycopg.Connection[Any], prefix: str) -> tuple[uuid.UUID, uuid.UUID]:
    """Return a new workspace id and the id of its owner."""
    slug = f"{prefix}-{uuid.uuid4().hex[:8]}"
    ws_id = services.create_workspace(conn, slug=slug, name=prefix)["workspace_id"]
    owner = services.add_workspace_owner(conn, workspace_slug=slug, email=f"{slug}@example.com")
    return ws_id, owner["user"]["user_id"]


def assert_before_chain(updates: list[dict[str, Any]], original: Any) -> None:
    """Of two updates, one replaced `original` and the other replaced the first one's result."""
    assert len(updates) == 2, updates
    firsts = [u for u in updates if u["before"] == original]
    assert len(firsts) == 1, updates
    (later,) = [u for u in updates if u is not firsts[0]]
    assert later["before"] == firsts[0]["after"], updates
