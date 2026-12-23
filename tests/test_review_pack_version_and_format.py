"""Red tests from the review of #301 and #303: invalid format packs and a stable pack version."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine import config, db, scheduler, services

FORMAT_YAML = "name: F\nslug: {slug}\nmin_words: {min_words}\nmax_words: 20\nstructure: [intro]\n"


def _format_pack(
    root: Path, slug: str = "linkedin", min_words: str = "10", rubric: str | None = None
) -> Path:
    pack = root / "linkedin"
    pack.mkdir(parents=True)
    text = FORMAT_YAML.format(slug=slug, min_words=min_words)
    (pack / "format.yaml").write_text(text, encoding="utf-8")
    if rubric is not None:
        (pack / "rubric.yaml").write_text(rubric, encoding="utf-8")
    return root


@pytest.mark.parametrize(
    ("pack", "problem"),
    [
        ({"slug": "linkedin-post"}, "slug"),
        ({"min_words": "abc"}, "min_words"),
        ({"rubric": "rubric:\n  - just text\n"}, "rubric"),
    ],
)
def test_an_invalid_format_pack_is_a_pack_error(
    tmp_path: Path, pack: dict[str, str], problem: str
) -> None:
    root = _format_pack(tmp_path, **pack)

    try:
        config.load_format_pack("linkedin", base_dir=root)
        error: Exception | None = None
    except Exception as exc:  # noqa: BLE001
        error = exc

    assert isinstance(error, config.PackValidationError), error
    assert problem in str(error)


def test_the_pack_version_does_not_depend_on_the_install_path(tmp_path: Path) -> None:
    versions = []
    for name in ("one", "two"):
        root = tmp_path / name
        _format_pack(root / "packs" / "formats")
        (root / "prompts").mkdir()
        (root / "prompts" / "write.md").write_text("write", encoding="utf-8")
        versions.append(
            config.compute_pack_version(
                "none", None, packs_dir=root / "packs", prompts_dir=root / "prompts"
            )
        )

    assert versions[0] == versions[1]


def test_snapshot_only_packs_give_different_versions(
    db_conn: psycopg.Connection[Any],
) -> None:
    pack = f"snap-{uuid.uuid4().hex[:8]}"
    versions = []
    for market in ("one", "two"):
        ws = services.create_workspace(db_conn, slug=f"{pack}-{market}", name=market)[
            "workspace_id"
        ]
        db_conn.execute("UPDATE workspaces SET industry_pack = %s WHERE id = %s", (pack, ws))
        db.set_workspace_config_key(
            db_conn,
            workspace_id=ws,
            key="industry_pack_snapshot",
            value={"slug": pack, "market": market},
        )
        versions.append(scheduler.workspace_pack_version(db_conn, workspace_id=ws))

    assert versions[0] != versions[1]


def test_a_broken_pack_folder_leaves_the_snapshot_in_the_version(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pack = f"broken-{uuid.uuid4().hex[:8]}"
    (tmp_path / "industries" / pack).mkdir(parents=True)  # no profile.yaml
    ws = services.create_workspace(db_conn, slug=pack, name=pack)["workspace_id"]
    db_conn.execute("UPDATE workspaces SET industry_pack = %s WHERE id = %s", (pack, ws))
    monkeypatch.setattr(config, "get_packs_roots", lambda: [tmp_path])

    versions = []
    for market in ("one", "two"):
        db.set_workspace_config_key(
            db_conn,
            workspace_id=ws,
            key="industry_pack_snapshot",
            value={"slug": pack, "market": market},
        )
        versions.append(scheduler.workspace_pack_version(db_conn, workspace_id=ws))

    assert versions[0] != versions[1]
