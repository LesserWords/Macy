"""M17-01 Red->Green: Studio names every API quick setup in both languages (#97, #98)."""

from __future__ import annotations

import json
from pathlib import Path

from engine.integrations.presets import INTEGRATION_PRESETS

LOCALES = Path(__file__).resolve().parent.parent / "web" / "src" / "locales"


def test_studio_catalogue_names_every_api_preset() -> None:
    """Each preset the API offers has a Studio label and description in pt-BR and en-US."""
    for locale in ("pt-BR", "en-US"):
        names = json.loads((LOCALES / f"{locale}.json").read_text(encoding="utf-8"))["presetNames"]
        for preset in INTEGRATION_PRESETS:
            assert names[preset]["label"], f"{locale}: {preset} label"
            assert names[preset]["description"], f"{locale}: {preset} description"
