"""M17-01 Red->Green tests: Studio tokens come from web/DESIGN.md and fonts are bundled (#98)."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DESIGN_MD = WEB / "DESIGN.md"
TOKENS_CSS = WEB / "src" / "design-tokens.css"
FONT_CDN = re.compile(r"fonts\.(googleapis|gstatic)\.com|use\.typekit\.net|fonts\.bunny\.net")


def _front_matter(text: str) -> dict[str, object]:
    _, block, _ = text.split("---\n", 2)
    data = yaml.safe_load(block)
    assert isinstance(data, dict)
    return data


def test_generated_css_matches_design_md() -> None:
    """Every DESIGN.md colour and radius appears unchanged in the generated Tailwind theme."""
    assert DESIGN_MD.is_file(), "web/DESIGN.md is the Studio token source (ADR-044)"
    tokens = _front_matter(DESIGN_MD.read_text(encoding="utf-8"))
    css = TOKENS_CSS.read_text(encoding="utf-8").lower()
    colors = tokens["colors"]
    rounded = tokens["rounded"]
    assert isinstance(colors, dict)
    assert isinstance(rounded, dict)
    assert "primary" in colors
    for name, value in colors.items():
        assert f"--color-{name}: {str(value).lower()};" in css, (
            f"run `npm --prefix web run tokens` ({name})"
        )
    for name, value in rounded.items():
        assert f"--radius-{name}: {value};" in css, f"run `npm --prefix web run tokens` ({name})"


def test_spacing_tokens_do_not_shadow_tailwind_sizes() -> None:
    """Tailwind v4 reads `--spacing-sm` for `max-w-sm`; size words would shrink layouts."""
    spacing = _front_matter(DESIGN_MD.read_text(encoding="utf-8"))["spacing"]
    assert isinstance(spacing, dict)
    sizes = {
        "3xs",
        "2xs",
        "xs",
        "sm",
        "md",
        "lg",
        "xl",
        "2xl",
        "3xl",
        "4xl",
        "5xl",
        "6xl",
        "7xl",
        "prose",
        "full",
    }
    assert sizes.isdisjoint(spacing)


def test_fonts_are_bundled_not_fetched() -> None:
    """Studio loads its open fonts from web/dist, never from a font CDN."""
    package = (WEB / "package.json").read_text(encoding="utf-8")
    assert '"@fontsource-variable/source-serif-4"' in package
    assert '"@fontsource-variable/public-sans"' in package
    css = (WEB / "src" / "index.css").read_text(encoding="utf-8")
    assert '@import "./design-tokens.css";' in css
    sources = [
        WEB / "index.html",
        *sorted((WEB / "src").rglob("*.ts*")),
        *sorted((WEB / "src").rglob("*.css")),
    ]
    offenders = [
        str(p.relative_to(ROOT)) for p in sources if FONT_CDN.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_ci_lints_design_md() -> None:
    """The CI `web` job lints DESIGN.md with the pinned open-source CLI."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    web_job = ci.split("\n  web:\n", 1)[1].split("\n\n  ", 1)[0]
    assert "@google/design.md@0.4.0 designmd lint web/DESIGN.md" in web_job
