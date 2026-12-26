"""Git packs, overlay context dirs, and prompt loader (ADR-009, ADR-032)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError

from engine.contracts import ImageSlotLimits

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INDUSTRY_PACK = "general"
DEFAULT_BRAND_FIXTURE_NAME = "seed_example.yaml"
DEFAULT_USER_AGENT = "MacyContentEngine/1.0"


class PackValidationError(Exception):
    """Raised when a pack file is corrupted, missing, or has invalid fields."""

    def __init__(self, file: str, field: str, message: str) -> None:
        self.file = file
        self.field = field
        self.message = message
        super().__init__(f"Pack validation error in '{file}' on field '{field}': {message}")


class IndustryPack(BaseModel):
    """Industry configuration loaded from git pack directory or workspace snapshot."""

    name: str
    slug: str
    market: str
    locales: list[str] = Field(default_factory=list)
    description: str
    sources: list[dict[str, Any]] = Field(default_factory=list)
    markdown_docs: dict[str, str] = Field(default_factory=dict)


class RubricCriterion(BaseModel):
    """Format evaluation rubric criterion."""

    criterion: str
    weight: int
    critical: bool = False


class FormatPack(BaseModel):
    """Format configuration and rubric loaded from git pack directory."""

    name: str
    slug: str
    min_words: int
    max_words: int
    structure: list[str] = Field(default_factory=list)
    rubric: list[RubricCriterion] = Field(default_factory=list)
    image_slots: ImageSlotLimits | None = None


def _env_path(name: str) -> Path | None:
    raw = os.getenv(name, "").strip()
    return Path(raw) if raw else None


def _dedupe_paths(paths: list[Path]) -> list[Path]:
    seen: set[Path] = set()
    ordered: list[Path] = []
    for path in paths:
        if path not in seen:
            seen.add(path)
            ordered.append(path)
    return ordered


def get_default_industry_pack() -> str:
    """Return configured default industry pack slug, falling back to neutral 'general'."""
    return os.getenv("MACY_DEFAULT_PACK", "").strip() or DEFAULT_INDUSTRY_PACK


def get_user_agent() -> str:
    """Return configured HTTP User-Agent string with neutral OSS default."""
    return os.getenv("MACY_USER_AGENT", "").strip() or DEFAULT_USER_AGENT


def get_packs_roots(explicit_base: Path | str | None = None) -> list[Path]:
    """Return ordered pack root search paths (env overlay > Pocket /data/context > OSS)."""
    if explicit_base is not None:
        return [Path(explicit_base)]
    roots: list[Path] = []
    if explicit_packs := _env_path("MACY_PACKS_DIR"):
        roots.append(explicit_packs)
    if ctx_dir := _env_path("MACY_CONTEXT_DIR"):
        roots.append(ctx_dir / "packs")
    data_dir = _env_path("MACY_DATA_DIR") or Path("/data")
    roots.append(data_dir / "context" / "packs")
    roots.append(REPO_ROOT / "packs")
    return _dedupe_paths(roots)


def get_fixtures_roots(explicit_base: Path | str | None = None) -> list[Path]:
    """Return ordered brand fixture search paths (env overlay > Pocket /data/context > OSS)."""
    if explicit_base is not None:
        return [Path(explicit_base)]
    roots: list[Path] = []
    if explicit_fixtures := _env_path("MACY_FIXTURES_DIR"):
        roots.append(explicit_fixtures)
    if ctx_dir := _env_path("MACY_CONTEXT_DIR"):
        roots.append(ctx_dir / "fixtures")
    data_dir = _env_path("MACY_DATA_DIR") or Path("/data")
    roots.append(data_dir / "context" / "fixtures")
    roots.append(REPO_ROOT / "fixtures")
    return _dedupe_paths(roots)


def list_available_brand_fixtures(base_dir: Path | str | None = None) -> dict[str, Path]:
    """Discover brand fixture YAML files merged across search layers (higher priority wins)."""
    merged: dict[str, Path] = {}
    for root in reversed(get_fixtures_roots(base_dir)):
        if not root.is_dir():
            continue
        for file_path in sorted(root.glob("*.y*ml")):
            if file_path.suffix.lower() in {".yaml", ".yml"} and file_path.is_file():
                merged[file_path.stem] = file_path
    return dict(sorted(merged.items()))


def resolve_brand_fixture_path(fixture_path: str | Path | None = None) -> Path:
    """Resolve a brand fixture path or filename across layered fixture roots."""
    raw = str(fixture_path).strip() if fixture_path is not None else ""
    if not raw:
        raw = os.getenv("MACY_DEFAULT_BRAND_FIXTURE", "").strip() or DEFAULT_BRAND_FIXTURE_NAME
    candidate = Path(raw)
    if candidate.is_file():
        return candidate
    if not candidate.is_absolute() and len(candidate.parts) == 1:
        for root in get_fixtures_roots():
            layered = root / candidate.name
            if layered.is_file():
                return layered
    return candidate


def get_default_brand_fixture() -> Path:
    """Return resolved default brand fixture path."""
    return resolve_brand_fixture_path(None)


_BRAND_LIST_FIELDS: tuple[str, ...] = (
    "capabilities",
    "prohibited_claims",
    "prohibited_phrases",
    "cta_rules",
)
_BRAND_DIRECTIVE_KEYS: frozenset[str] = frozenset(
    {
        "extends",
        "capabilities_add",
        "capabilities_remove",
        "prohibited_phrases_add",
        "prohibited_claims_add",
    }
)


def _dedupe_str_entries(items: list[Any]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in items:
        text = str(raw).strip()
        if text and text not in seen:
            seen.add(text)
            ordered.append(text)
    return ordered


def _resolve_parent_fixture(parent_ref: str, current_file: Path) -> Path:
    ref_path = Path(parent_ref)
    if ref_path.is_file():
        return ref_path.resolve()
    relative = current_file.parent / ref_path
    if relative.is_file():
        return relative.resolve()
    for root in get_fixtures_roots():
        layered = root / ref_path.name
        if layered.is_file():
            return layered.resolve()
    msg = f"Parent brand fixture not found: '{parent_ref}'"
    raise ValueError(msg)


def _merge_brand_list_field(
    parent_vals: list[Any],
    child: dict[str, Any],
    *,
    field: str,
) -> list[str]:
    base_list = list(child[field]) if field in child else list(parent_vals)
    remove_key = f"{field}_remove"
    add_key = f"{field}_add"
    if remove_key in child:
        to_remove = {str(x).strip() for x in (child.get(remove_key) or [])}
        base_list = [x for x in base_list if str(x).strip() not in to_remove]
    if add_key in child:
        base_list.extend(child.get(add_key) or [])
    return _dedupe_str_entries(base_list)


def load_brand_fixture_dict(
    fixture_path: str | Path,
    *,
    _visited: tuple[Path, ...] = (),
) -> dict[str, Any]:
    """Load a brand fixture YAML mapping, resolving acyclic `extends` directives at load time."""
    resolved = resolve_brand_fixture_path(fixture_path).resolve()
    if resolved in _visited:
        chain = " -> ".join(p.name for p in (*_visited, resolved))
        msg = f"Circular brand fixture extends detected: {chain}"
        raise ValueError(msg)
    if not resolved.is_file():
        msg = f"Fixture file not found: {resolved}"
        raise ValueError(msg)

    raw = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        msg = f"Brand fixture '{resolved}' must be a YAML mapping"
        raise ValueError(msg)

    parent_ref = str(raw.get("extends") or "").strip()
    merged: dict[str, Any] = {}
    if parent_ref:
        parent_path = _resolve_parent_fixture(parent_ref, resolved)
        merged = load_brand_fixture_dict(parent_path, _visited=(*_visited, resolved))

    for key, val in raw.items():
        if key not in _BRAND_DIRECTIVE_KEYS and key not in _BRAND_LIST_FIELDS:
            merged[key] = val

    for field in _BRAND_LIST_FIELDS:
        merged[field] = _merge_brand_list_field(
            list(merged.get(field) or []),
            raw,
            field=field,
        )
    return merged


def _industry_search_dirs(base_dir: Path | str | None) -> list[Path]:
    if base_dir is not None:
        return [Path(base_dir)]
    return [root / "industries" for root in get_packs_roots()]


def _format_search_dirs(base_dir: Path | str | None) -> list[Path]:
    if base_dir is not None:
        return [Path(base_dir)]
    return [root / "formats" for root in get_packs_roots()]


_PACK_SLUG = re.compile(r"[a-z0-9-]+")


def _pack_child(parent: Path, slug: str) -> Path | None:
    """Return `parent/slug` if the slug is safe and the directory resolves inside `parent`."""
    if not _PACK_SLUG.fullmatch(slug):
        return None
    candidate = parent / slug
    if candidate.is_dir() and candidate.resolve().is_relative_to(parent.resolve()):
        return candidate
    return None


def _resolve_pack_dir(search_dirs: list[Path], slug: str) -> Path:
    if not _PACK_SLUG.fullmatch(slug):
        msg = f"Invalid pack slug {slug[:64]!r}: use lowercase letters, digits or '-' only"
        raise PackValidationError("pack_dir", "slug", msg)
    for parent in search_dirs:
        if candidate := _pack_child(parent, slug):
            return candidate
    fallback_dir = search_dirs[0] / slug
    raise PackValidationError("pack_dir", "directory", f"Directory {fallback_dir} not found")


def list_available_industry_packs(base_dir: Path | str | None = None) -> list[str]:
    """Discover industry pack slugs across search layers."""
    slugs: set[str] = set()
    for parent in _industry_search_dirs(base_dir):
        if not parent.is_dir():
            continue
        for entry in parent.iterdir():
            if entry.is_dir() and (entry / "profile.yaml").is_file():
                slugs.add(entry.name)
    return sorted(slugs)


def list_available_format_packs(base_dir: Path | str | None = None) -> list[str]:
    """Discover format pack slugs across search layers."""
    slugs: set[str] = set()
    for parent in _format_search_dirs(base_dir):
        if parent.is_dir():
            slugs.update(e.name for e in parent.iterdir() if (e / "format.yaml").is_file())
    return sorted(slugs)


class UnknownBriefFormatError(ValueError):
    """A stored brief names a format no pack has; each surface adds its own repair (#329)."""

    def __init__(self, message: str, *, opportunity_id: uuid.UUID) -> None:
        super().__init__(message)
        self.opportunity_id = opportunity_id
        self.draft = False  # a stored draft was refused: it keeps its old brief
        self.new_brief_id: uuid.UUID | None = None  # the idea's latest brief, when it is usable


def is_installed_format(format_slug: str | None) -> bool:
    """Whether a stored format (none means `blog`) names a format pack."""
    return (format_slug or "blog") in list_available_format_packs()


def require_format_slug(format_slug: str) -> str:
    """Return `format_slug` if it names a known format pack, else raise ValueError."""
    known = list_available_format_packs()
    if format_slug not in known:
        msg = f"Unknown format_slug {format_slug[:64]!r}; known formats: {', '.join(known)}"
        raise ValueError(msg)
    return format_slug


def require_format_pack(format_slug: str) -> FormatPack:
    """Return the loaded format pack, else raise ValueError: unknown or invalid."""
    require_format_slug(format_slug)
    try:
        return load_format_pack(format_slug)
    except (PackValidationError, UnicodeDecodeError, OSError) as exc:
        msg = f"Format pack '{format_slug}' is invalid: {exc}"
        raise ValueError(msg) from exc


def require_stored_format_pack(format_slug: str | None, *, opportunity_id: uuid.UUID) -> FormatPack:
    """Load the format of a stored brief; an unknown one raises `UnknownBriefFormatError`."""
    slug = format_slug or "blog"
    try:
        require_format_slug(slug)
    except ValueError as exc:
        raise UnknownBriefFormatError(str(exc), opportunity_id=opportunity_id) from exc
    return require_format_pack(slug)


def _safe_load_yaml(file_path: Path, filename_for_error: str) -> dict[str, Any]:
    if not file_path.exists():
        raise PackValidationError(filename_for_error, "file", "File does not exist")
    try:
        data = yaml.safe_load(file_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise PackValidationError(filename_for_error, "root", "Expected YAML mapping")
        return data
    except (yaml.YAMLError, ValueError) as e:  # PyYAML: ValueError on an impossible date
        raise PackValidationError(filename_for_error, "syntax", str(e)) from e


def load_industry_pack(pack_slug: str, base_dir: Path | str | None = None) -> IndustryPack:
    """Load and validate an industry pack across layered search paths."""
    try:
        return _read_industry_pack(pack_slug, base_dir)
    except (ValidationError, UnicodeDecodeError, OSError, TypeError) as exc:
        raise PackValidationError(pack_slug, "value", str(exc)) from exc


def _read_industry_pack(pack_slug: str, base_dir: Path | str | None) -> IndustryPack:
    pack_dir = _resolve_pack_dir(_industry_search_dirs(base_dir), pack_slug)

    profile_path = pack_dir / "profile.yaml"
    profile_data = _safe_load_yaml(profile_path, "profile.yaml")

    for field in ("name", "slug", "market", "locales", "description"):
        if field not in profile_data:
            raise PackValidationError("profile.yaml", field, f"Missing required field '{field}'")

    sources_path = pack_dir / "sources.yaml"
    sources: list[dict[str, Any]] = []
    if sources_path.exists():
        sources_data = _safe_load_yaml(sources_path, "sources.yaml")
        sources = sources_data.get("sources", [])

    markdown_docs: dict[str, str] = {}
    for md_file in pack_dir.glob("*.md"):
        markdown_docs[md_file.stem] = md_file.read_text(encoding="utf-8")

    return IndustryPack(
        name=profile_data["name"],
        slug=profile_data["slug"],
        market=profile_data["market"],
        locales=profile_data["locales"],
        description=profile_data["description"],
        sources=sources,
        markdown_docs=markdown_docs,
    )


def resolve_industry_pack_dict(
    pack_slug: str | None,
    workspace_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Load industry pack dict from layered dirs, falling back to workspace DB snapshot."""
    if pack_slug:
        try:
            return load_industry_pack(pack_slug).model_dump(mode="json")
        except PackValidationError:
            pass
    if isinstance(workspace_config, Mapping):
        snap = workspace_config.get("industry_pack_snapshot")
        if isinstance(snap, Mapping) and (not pack_slug or snap.get("slug") == pack_slug):
            return dict(snap)
    return {"slug": pack_slug} if pack_slug else {}


def load_format_pack(format_slug: str, base_dir: Path | str | None = None) -> FormatPack:
    """Load and validate a content format pack and rubric across layered search paths."""
    pack_dir = _resolve_pack_dir(_format_search_dirs(base_dir), format_slug)

    format_path = pack_dir / "format.yaml"
    format_data = _safe_load_yaml(format_path, "format.yaml")

    for field in ("name", "slug", "min_words", "max_words", "structure"):
        if field not in format_data:
            raise PackValidationError("format.yaml", field, f"Missing required field '{field}'")

    # A brief stores this slug and later loads the pack by it, so it must name the directory.
    if format_data["slug"] != format_slug:
        msg = f"Slug '{format_data['slug']}' differs from the directory '{format_slug}'"
        raise PackValidationError("format.yaml", "slug", msg)

    rubric_path = pack_dir / "rubric.yaml"
    rubric_items: list[RubricCriterion] = []
    if rubric_path.exists():
        rubric_data = _safe_load_yaml(rubric_path, "rubric.yaml")
        try:
            rubric_items = [RubricCriterion(**item) for item in rubric_data.get("rubric", [])]
        except (TypeError, ValidationError) as exc:
            raise PackValidationError("rubric.yaml", "rubric", str(exc)) from exc

    try:
        return FormatPack(
            name=format_data["name"],
            slug=format_data["slug"],
            min_words=format_data["min_words"],
            max_words=format_data["max_words"],
            structure=format_data["structure"],
            rubric=rubric_items,
            image_slots=format_data.get("image_slots"),
        )
    except ValidationError as exc:
        raise PackValidationError("format.yaml", "value", str(exc)) from exc


def load_prompt(prompt_name: str, base_dir: Path | str = "prompts") -> str:
    """Load a markdown prompt template from the prompts directory."""
    name = prompt_name if prompt_name.endswith(".md") else f"{prompt_name}.md"
    prompt_path = Path(base_dir) / name
    if not prompt_path.exists():
        raise PackValidationError(name, "prompt", f"Prompt template '{name}' not found")
    return prompt_path.read_text(encoding="utf-8")


def _optional_pack_subdir(
    kind: str,
    slug: str,
    packs_dir: Path | str | None,
) -> Path | None:
    search_dirs = (
        [Path(packs_dir) / kind]
        if packs_dir is not None
        else [root / kind for root in get_packs_roots()]
    )
    for parent in search_dirs:
        if candidate := _pack_child(parent, slug):
            return candidate
    return None


def compute_pack_version(
    industry_slug: str,
    format_slug: str | None,
    packs_dir: Path | str | None = None,
    prompts_dir: Path | str = REPO_ROOT / "prompts",
    industry_snapshot: Mapping[str, Any] | None = None,
) -> str:
    """Compute a deterministic SHA-256 hash across resolved pack and prompt files.

    A `format_slug` of None hashes every format pack found in the search dirs.
    `industry_snapshot` is for an industry pack that does not load from its directory.
    Only names relative to each pack are hashed, so an install path changes nothing.
    """
    hasher = hashlib.sha256()

    industry_path = _optional_pack_subdir("industries", industry_slug, packs_dir)
    format_slugs = (
        list_available_format_packs(None if packs_dir is None else Path(packs_dir) / "formats")
        if format_slug is None
        else [format_slug]
    )
    prompts_path = Path(prompts_dir)

    all_files: list[tuple[str, Path]] = []
    roots = [(f"industries/{industry_slug}", industry_path)]
    roots += [
        (f"formats/{s}", _optional_pack_subdir("formats", s, packs_dir)) for s in format_slugs
    ]
    for prefix, root in roots:
        if root is not None:
            all_files.extend(
                (f"{prefix}/{f.relative_to(root).as_posix()}", f)
                for f in root.rglob("*")
                if f.is_file()
            )
    if prompts_path.exists():
        all_files.extend((f"prompts/{f.name}", f) for f in prompts_path.glob("*.md") if f.is_file())

    for name, file_path in sorted(all_files):
        if file_path.suffix not in {".yaml", ".yml", ".md"}:
            continue  # editor and OS files are not pack content
        content = file_path.read_bytes().replace(b"\r\n", b"\n")
        hasher.update(f"{name}\0{len(content)}\0".encode())
        hasher.update(content)
    if industry_snapshot is not None:
        hasher.update(json.dumps(dict(industry_snapshot), sort_keys=True, default=str).encode())

    return hasher.hexdigest()
