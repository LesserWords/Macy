"""Blog article writer, claim provenance validator, and revision persistence (F13, ADR-002)."""

from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
from frontmatter.default_handlers import YAMLHandler
from pydantic import ValidationError

from engine import config, db, events, llm
from engine.contracts import (
    CITABLE_FETCH_STATUSES,
    IMAGE_MARKER_RE,
    MAX_DRAFT_CHARS,
    BrandProfile,
    ContentDraft,
    EditorialBrief,
    Finding,
    ImageSlot,
    image_briefs_enabled,
)
from engine.integrations.fakes import FakeLLM
from engine.integrations.ports import LLMPort
from engine.plain_yaml import UNSAVABLE_RE, PlainYAMLError, load_plain_yaml
from engine.strategy.brief import (
    _coerce_mapping,
    _load_format_pack,
    _safe_load_industry_pack,
    image_plan,
)

PROMPT_FILE = Path(__file__).resolve().parent.parent.parent / "prompts" / "write_blog.md"
WRITE_VERSION_PREFIX = "write_blog.md"
MAX_DRAFT_REVISION = 2
MAX_IMPORT_BYTES = 10 * 1024 * 1024
MAX_FRONT_MATTER_FIELDS = {"title": 300, "slug": 300, "meta_description": 500}
MAX_SOURCE_URLS = 200
MAX_IMPORT_PDF_PAGES = 50
_OTHER_FORMAT_RE = re.compile(r"\{\s*(?:\"|$)|\+{3,}\s*$", re.MULTILINE)
_EMPTY_LINE_RE = re.compile(r"\n[ \t]*\n(?=\S)")
_EMPTY_LINE = (
    "The text between the first two `---` lines has an empty line. "
    "Remove it, add the closing `---` line, "
    "or remove the first line if it is not metadata."
)
_NO_END = (
    "The first line starts with `---`, but no complete block follows. "
    "Add the closing `---` line, or remove the first line."
)
_NOT_A_MAP = (
    "The text between the first two `---` lines is not `name: value` lines. "
    "Correct it, or remove the lines."
)
_OTHER_FORMAT = (
    "The draft starts with JSON or TOML lines. Write them as `name: value` lines between "
    "two `---` lines, or remove them."
)
_LONG_DRAFT = f"The draft is longer than {MAX_DRAFT_CHARS} characters."


class InvalidDraftProvenanceError(ValueError):
    """Raised when a draft fact claim lacks a valid workspace document reference."""


class DraftRevisionLimitReachedError(ValueError):
    """Raised when attempting to create a draft revision beyond revision 2 (F13 AC3)."""


@dataclass(frozen=True)
class _WritePromptInputSpec:
    """Bundled dynamic inputs for writer prompt user payload construction."""

    brief: EditorialBrief
    evidence_documents: list[dict[str, Any]]
    locale: str
    revision: int
    findings: Sequence[Finding | dict[str, Any] | str] | None
    image_plan: dict[str, Any] | None = None


@dataclass(frozen=True)
class _WriteExecutionSpec:
    """Execution parameters for persistent draft generation."""

    workspace_id: uuid.UUID
    brief_id: uuid.UUID
    findings: Sequence[Finding | dict[str, Any] | str] | None
    actor_user_id: uuid.UUID | None
    offline: bool
    llm_adapter: LLMPort | None
    model: str | None


def get_write_prompt_and_version() -> tuple[str, str]:
    """Load prompts/write_blog.md and return (content, deterministic sha256 tag)."""
    if not PROMPT_FILE.exists():
        msg = f"Writer prompt template missing at {PROMPT_FILE}"
        raise FileNotFoundError(msg)
    body = PROMPT_FILE.read_text(encoding="utf-8")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    return body, f"{WRITE_VERSION_PREFIX}:{digest}"


def build_write_system_prompt(
    *,
    base_prompt: str,
    brand_profile: BrandProfile | dict[str, Any],
    brand_version: int = 1,
    industry_pack: dict[str, Any] | None = None,
    format_pack: dict[str, Any] | None = None,
) -> str:
    """Assemble cacheable writer system prompt from template, brand, industry, and format."""
    brand_map = _coerce_mapping(brand_profile)
    ind_map = _coerce_mapping(industry_pack)
    fmt_map = _coerce_mapping(format_pack) or {"slug": "blog", "min_words": 800, "max_words": 2500}

    blocks = [
        base_prompt.strip(),
        "## Pinned Brand Voice & Compliance",
        f"- Pinned Brand Version: v{brand_version}",
        f"- Voice: {brand_map.get('voice', '')}",
        f"- Positioning: {brand_map.get('positioning', '')}",
        f"- Capabilities: {', '.join(brand_map.get('capabilities', []))}",
        f"- Disallowed Claims: {', '.join(brand_map.get('prohibited_claims', []))}",
        f"- Forbidden Regex Patterns: {', '.join(brand_map.get('prohibited_phrases', []))}",
        f"- CTA Directives: {' | '.join(brand_map.get('cta_rules', []))}",
        "## Article Format Specification",
        f"- Format: {fmt_map.get('slug', 'blog')}",
        f"- Word Range: {fmt_map.get('min_words', 800)}-{fmt_map.get('max_words', 2500)}",
        f"- Required Sections: {', '.join(fmt_map.get('structure', []))}",
    ]
    if ind_map:
        blocks.extend(
            [
                "## Industry Context",
                f"- Industry: {ind_map.get('name', ind_map.get('slug', ''))}",
                f"- Focus: {ind_map.get('description', '')}",
            ]
        )
    return "\n\n".join(blocks)


def _normalize_finding_entry(item: Finding | dict[str, Any] | str) -> dict[str, str]:
    if isinstance(item, Finding):
        item = item.model_dump()
    if isinstance(item, dict):
        entry = {
            "criterion": str(item.get("criterion") or "editorial_review"),
            "severity": str(item.get("severity") or "major"),
            "detail": str(item.get("detail") or ""),
            "responsible_module": str(item.get("responsible_module") or "write"),
        }
        # The passage the finding is about (M18-06, ADR-048), so the revision fixes that text.
        quote = str(item.get("quote") or "").strip()[:500]
        if quote:
            entry["quote"] = quote
        return entry
    return {
        "criterion": "editorial_review",
        "severity": "major",
        "detail": str(item),
        "responsible_module": "write",
    }


def _prepare_write_user_input(spec: _WritePromptInputSpec) -> dict[str, Any]:
    normalized_findings = [_normalize_finding_entry(f) for f in (spec.findings or [])]
    return {
        "locale": spec.locale,
        "revision": spec.revision,
        "brief": spec.brief.model_dump(mode="json"),
        "evidence_documents": spec.evidence_documents,
        "findings": normalized_findings,
    } | ({"image_plan": spec.image_plan} if spec.image_plan else {})


def _apply_image_switch(
    draft: ContentDraft, *, enabled: bool, keep: list[ImageSlot] | None = None
) -> ContentDraft:
    if enabled:
        # A revision keeps the previous revision's slots (ids, prompts, asset_url) as they were.
        # A model never sets asset_url: only update_image_slot does (ADR-048 §6).
        slots = keep or [s.model_copy(update={"asset_url": None}) for s in draft.image_slots]
        return draft.model_copy(update={"image_slots": slots})
    body = IMAGE_MARKER_RE.sub("", draft.body_md)
    return draft.model_copy(update={"image_slots": [], "body_md": re.sub(r"\n{3,}", "\n\n", body)})


def load_stored_format_pack(
    format_slug: str | None, *, opportunity_id: uuid.UUID
) -> dict[str, Any]:
    """Load the format of a stored brief as a dict; an unknown one raises with its idea."""
    pack = config.require_stored_format_pack(format_slug, opportunity_id=opportunity_id)
    return pack.model_dump(mode="json")


def _previous_image_slots(latest_draft: dict[str, Any] | None) -> list[ImageSlot]:
    payload = (latest_draft or {}).get("payload") or {}
    return [ImageSlot.model_validate(s) for s in payload.get("image_slots") or []]


def _revision_image_plan(
    format_pack: dict[str, Any], enabled: bool, keep: list[ImageSlot]
) -> dict[str, Any] | None:
    plan = image_plan(format_pack, enabled=enabled)
    if plan and keep:
        return plan | {"keep_slots": [s.model_dump(mode="json") for s in keep]}
    return plan


def _parse_claim_source_uuid(raw_source: Any) -> uuid.UUID | None:
    if raw_source is None or not str(raw_source).strip():
        return None
    try:
        return uuid.UUID(str(raw_source))
    except (ValueError, TypeError, AttributeError) as exc:
        msg = f"Invalid document UUID in draft claim: '{raw_source}'"
        raise InvalidDraftProvenanceError(msg) from exc


def _verify_claim_doc_exists(
    doc_uuid: uuid.UUID,
    *,
    valid_document_ids: set[uuid.UUID] | None = None,
    conn: psycopg.Connection[Any] | None = None,
    workspace_id: uuid.UUID | None = None,
) -> None:
    if conn is not None and workspace_id is not None:
        if db.get_document(conn, workspace_id=workspace_id, document_id=doc_uuid) is None:
            msg = (
                f"Document '{doc_uuid}' cited in draft claim was not found "
                f"in workspace {workspace_id}"
            )
            raise InvalidDraftProvenanceError(msg)
    elif valid_document_ids is not None and doc_uuid not in valid_document_ids:
        msg = f"Document '{doc_uuid}' is not present in workspace evidence documents"
        raise InvalidDraftProvenanceError(msg)


def validate_draft_claim_provenance(
    draft: ContentDraft,
    *,
    valid_document_ids: set[uuid.UUID] | None = None,
    conn: psycopg.Connection[Any] | None = None,
    workspace_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """Verify every claim's provenance and return normalized claim rows for draft_claims."""
    normalized_rows: list[dict[str, Any]] = []
    for claim in draft.claims:
        doc_uuid = _parse_claim_source_uuid(claim.source_id)
        if claim.kind == "fact" and doc_uuid is None:
            msg = f"Fact claim '{claim.text}' is missing a source_id"
            raise InvalidDraftProvenanceError(msg)

        if doc_uuid is not None:
            _verify_claim_doc_exists(
                doc_uuid,
                valid_document_ids=valid_document_ids,
                conn=conn,
                workspace_id=workspace_id,
            )
            claim.source_id = str(doc_uuid)

        normalized_rows.append(
            {
                "kind": claim.kind,
                "text": claim.text,
                "document_id": doc_uuid,
            }
        )
    return normalized_rows


def _call_write_llm(**kwargs: Any) -> ContentDraft:
    try:
        return llm.structured_call(
            stage="write",
            model_cls=ContentDraft,
            reasoning_effort="high",
            **kwargs,
        )
    except ValidationError as exc:
        if "source_id" in str(exc):
            msg = f"Invalid document UUID in draft claim: {exc}"
            raise InvalidDraftProvenanceError(msg) from exc
        raise


def write_draft_with_prompt(  # noqa: PLR0913
    *,
    brief: EditorialBrief | dict[str, Any],
    evidence_documents: list[dict[str, Any]],
    brand_profile: BrandProfile | dict[str, Any],
    brand_version: int = 1,
    locale: str = "pt-BR",
    revision: int = 0,
    findings: Sequence[Finding | dict[str, Any] | str] | None = None,
    industry_pack: dict[str, Any] | None = None,
    format_pack: dict[str, Any] | None = None,
    llm_adapter: LLMPort | None = None,
    model: str | None = None,
    image_briefs: bool = True,
    conn: psycopg.Connection[Any] | None = None,
    workspace_id: uuid.UUID | None = None,
    run_id: uuid.UUID | None = None,
) -> ContentDraft:
    """Pure article drafting helper evaluated against prompts/write_blog.md and ContentDraft."""
    validated_brief = (
        brief if isinstance(brief, EditorialBrief) else EditorialBrief.model_validate(brief)
    )
    validated_brand = (
        brand_profile
        if isinstance(brand_profile, BrandProfile)
        else BrandProfile.model_validate(brand_profile)
    )
    resolved_format = format_pack or _load_format_pack(validated_brief.format or "blog")
    base_prompt, prompt_ver = get_write_prompt_and_version()
    system_prompt = build_write_system_prompt(
        base_prompt=base_prompt,
        brand_profile=validated_brand,
        brand_version=brand_version,
        industry_pack=industry_pack,
        format_pack=resolved_format,
    )
    input_payload = _prepare_write_user_input(
        _WritePromptInputSpec(
            brief=validated_brief,
            evidence_documents=evidence_documents,
            locale=locale,
            revision=revision,
            findings=findings,
            image_plan=image_plan(resolved_format, enabled=image_briefs),
        )
    )

    draft_model = _apply_image_switch(
        _call_write_llm(
            prompt=system_prompt,
            input=input_payload,
            workspace_id=workspace_id,
            run_id=run_id,
            conn=conn,
            plugin=llm.metered_adapter(conn, workspace_id, llm_adapter, run_id),
            prompt_version=prompt_ver,
            model=model,
        ),
        enabled=image_briefs,
    )

    if evidence_documents:
        valid_ids = {
            uuid.UUID(str(doc["id"])) for doc in evidence_documents if doc.get("id") is not None
        }
        validate_draft_claim_provenance(draft_model, valid_document_ids=valid_ids)

    return draft_model


def _format_doc_row_for_writer(doc_row: dict[str, Any]) -> dict[str, Any]:
    raw_meta = doc_row.get("meta")
    meta = raw_meta if isinstance(raw_meta, dict) else {}
    raw_facts = meta.get("facts")
    facts = raw_facts if isinstance(raw_facts, list) else []
    summary = str(
        meta.get("summary") or doc_row.get("extracted_text") or doc_row.get("title") or ""
    )
    return {
        "id": str(doc_row["id"]),
        "title": str(doc_row.get("title") or ""),
        "source_name": str(meta.get("source_name") or "evidence"),
        "source_role": str(meta.get("source_role") or "data"),
        "url": str(doc_row.get("canonical_url") or doc_row.get("url") or ""),
        "published_at": str(doc_row.get("published_at") or ""),
        "summary": summary[:500],
        "facts": [str(f) for f in facts[:5]],
    }


def _resolve_brief_evidence_docs(
    conn: psycopg.Connection[Any],
    *,
    ws_id: uuid.UUID,
    brief_ctx: dict[str, Any],
    brief_model: EditorialBrief,
) -> list[dict[str, Any]]:
    primary_uuid = uuid.UUID(str(brief_ctx["primary_document_id"]))
    candidate_ids = list(
        dict.fromkeys(
            [*(uuid.UUID(str(rf.source_id)) for rf in brief_model.required_facts), primary_uuid]
        )
    )
    docs: list[dict[str, Any]] = []
    for doc_uuid in candidate_ids:
        doc_row = db.get_document(conn, workspace_id=ws_id, document_id=doc_uuid)
        if (
            doc_row is not None
            and str(doc_row.get("fetch_status") or "ok") in CITABLE_FETCH_STATUSES
        ):
            docs.append(_format_doc_row_for_writer(doc_row))
    return docs


def _execute_write(conn: psycopg.Connection[Any], spec: _WriteExecutionSpec) -> dict[str, Any]:
    brief_ctx = db.get_brief_writing_context(
        conn, workspace_id=spec.workspace_id, brief_id=spec.brief_id
    )
    if brief_ctx is None:
        msg = f"Brief {spec.brief_id} not found in workspace {spec.workspace_id}"
        raise ValueError(msg)

    latest_draft = db.get_latest_draft_for_brief(
        conn, workspace_id=spec.workspace_id, brief_id=spec.brief_id
    )
    brief_next = 0 if latest_draft is None else int(latest_draft["revision"]) + 1
    opp_max = db.get_max_draft_revision_for_opportunity(
        conn,
        workspace_id=spec.workspace_id,
        opportunity_id=uuid.UUID(str(brief_ctx["opportunity_id"])),
    )
    opp_next = 0 if opp_max is None else opp_max + 1
    next_revision = max(brief_next, opp_next)
    if next_revision > MAX_DRAFT_REVISION:
        msg = (
            f"Brief {spec.brief_id} has already reached maximum revision "
            f"{MAX_DRAFT_REVISION}; revision {next_revision} is not allowed"
        )
        raise DraftRevisionLimitReachedError(msg)

    brief_model = EditorialBrief.model_validate(brief_ctx["brief_payload"])
    brand_model = BrandProfile.model_validate(brief_ctx["brand_payload"])
    brand_version = int(brief_ctx["brand_version"])
    locale = str(brief_ctx.get("campaign_locale") or "pt-BR")

    evidence_docs = _resolve_brief_evidence_docs(
        conn, ws_id=spec.workspace_id, brief_ctx=brief_ctx, brief_model=brief_model
    )
    industry_pack = _safe_load_industry_pack(
        brief_ctx.get("industry_pack"), brief_ctx.get("workspace_config")
    )
    format_pack = load_stored_format_pack(
        brief_model.format, opportunity_id=uuid.UUID(str(brief_ctx["opportunity_id"]))
    )
    image_briefs = image_briefs_enabled(brief_ctx.get("campaign_config"))
    keep_slots = _previous_image_slots(latest_draft)
    base_prompt, prompt_ver = get_write_prompt_and_version()
    system_prompt = build_write_system_prompt(
        base_prompt=base_prompt,
        brand_profile=brand_model,
        brand_version=brand_version,
        industry_pack=industry_pack,
        format_pack=format_pack,
    )
    input_payload = _prepare_write_user_input(
        _WritePromptInputSpec(
            brief=brief_model,
            evidence_documents=evidence_docs,
            locale=locale,
            revision=next_revision,
            findings=spec.findings,
            image_plan=_revision_image_plan(format_pack, image_briefs, keep_slots),
        )
    )

    resolved_llm = spec.llm_adapter or (FakeLLM() if spec.offline else None)
    draft_model = _apply_image_switch(
        _call_write_llm(
            prompt=system_prompt,
            input=input_payload,
            workspace_id=spec.workspace_id,
            run_id=uuid.UUID(str(brief_ctx["run_id"])),
            conn=conn,
            plugin=resolved_llm,
            prompt_version=prompt_ver,
            model=spec.model,
        ),
        enabled=image_briefs,
        keep=keep_slots,
    )

    claim_rows = validate_draft_claim_provenance(
        draft_model, conn=conn, workspace_id=spec.workspace_id
    )

    draft_row = db.create_next_draft_revision(
        conn,
        workspace_id=spec.workspace_id,
        brief_id=spec.brief_id,
        prompt_version=prompt_ver,
        schema_version=draft_model.schema_version,
        payload=draft_model.model_dump(mode="json"),
        claims=claim_rows,
        revision=next_revision,
    )

    emit_draft_created(
        conn,
        workspace_id=spec.workspace_id,
        draft_row=draft_row,
        brief_ctx=brief_ctx,
        draft=draft_model,
        claims_count=len(claim_rows),
        actor_user_id=spec.actor_user_id,
    )
    return draft_row


def emit_draft_created(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_row: dict[str, Any],
    brief_ctx: dict[str, Any],
    draft: ContentDraft,
    claims_count: int,
    actor_user_id: uuid.UUID | None,
) -> None:
    """Emit draft.created for a stored draft revision, written or imported (#298)."""
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="draft.created",
        entity_type="draft",
        entity_id=uuid.UUID(str(draft_row["id"])),
        payload={
            "draft_id": str(draft_row["id"]),
            "brief_id": str(brief_ctx["id"]),
            "opportunity_id": str(brief_ctx["opportunity_id"]),
            "run_id": str(brief_ctx["run_id"]),
            "revision": int(draft_row["revision"]),
            "claims_count": claims_count,
            "title": draft.title,
            "slug": draft.slug,
        },
        actor_user_id=actor_user_id,
    )


def write(  # noqa: PLR0913
    brief: uuid.UUID | str | dict[str, Any],
    findings: Sequence[Finding | dict[str, Any] | str] | None = None,
    *,
    conn: psycopg.Connection[Any] | None = None,
    workspace_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    offline: bool = False,
    llm_adapter: LLMPort | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Generate and persist a sourced ContentDraft and draft_claims rows for a brief (F13)."""
    if isinstance(brief, dict):
        brief_uuid = uuid.UUID(str(brief["id"]))
        raw_ws = workspace_id or brief.get("workspace_id")
    else:
        brief_uuid = uuid.UUID(str(brief))
        raw_ws = workspace_id

    if raw_ws is None:
        msg = "workspace_id is required to write an article draft"
        raise ValueError(msg)
    ws_uuid = uuid.UUID(str(raw_ws))

    spec = _WriteExecutionSpec(
        workspace_id=ws_uuid,
        brief_id=brief_uuid,
        findings=findings,
        actor_user_id=actor_user_id,
        offline=offline,
        llm_adapter=llm_adapter,
        model=model,
    )
    if conn is not None:
        return _execute_write(conn, spec)
    with db.get_connection() as managed_conn:
        return _execute_write(managed_conn, spec)


def _slugify_text(text: str) -> str:
    """Convert arbitrary title text into a lowercase hyphenated ASCII slug."""
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return cleaned or "imported-draft"


def _extract_h1_title(body_md: str) -> str | None:
    """Return the first Markdown H1 heading text if present."""
    for line in body_md.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            heading = stripped[2:].strip()
            if heading:
                return heading
    return None


def _default_meta_description(body_md: str, fallback: str) -> str:
    """Derive a concise meta description from the first non-heading paragraph."""
    for line in body_md.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped[:155]
    return fallback[:155]


def extract_file_to_markdown(file_path: Path | str) -> str:
    """Extract UTF-8 Markdown from a .md or .pdf file with 10 MB / 50-page limits (M5-07)."""
    path = Path(file_path)
    if not path.is_file():
        msg = f"File not found: {path}"
        raise FileNotFoundError(msg)

    suffix = path.suffix.lower()
    if suffix not in {".md", ".pdf"}:
        msg = f"Unsupported file extension '{suffix}'; expected .md or .pdf."
        raise ValueError(msg)

    size_bytes = path.stat().st_size
    if size_bytes > MAX_IMPORT_BYTES:
        msg = f"File exceeds maximum allowed size of 10 MB ({size_bytes} bytes)."
        raise ValueError(msg)

    if suffix == ".md":
        return path.read_text(encoding="utf-8")

    import pymupdf
    import pymupdf4llm  # type: ignore[import-untyped]

    with pymupdf.open(path) as doc:  # type: ignore[no-untyped-call]
        page_count = len(doc)
        if page_count > MAX_IMPORT_PDF_PAGES:
            msg = f"PDF exceeds maximum allowed 50 pages ({page_count} pages)."
            raise ValueError(msg)
        # The layout step takes about 30 s for a text of this length.
        if sum(len(page.get_text()) for page in doc) > MAX_DRAFT_CHARS:
            raise ValueError(_LONG_DRAFT)
        return str(pymupdf4llm.to_markdown(doc))


def _strip_hidden_start(text: str) -> str:
    """Leave out white space and characters without a shape, such as a byte-order mark."""
    for start, char in enumerate(text):
        if not char.isspace() and unicodedata.category(char) not in {"Cc", "Cf"}:
            return text[start:]
    return ""


def split_front_matter(markdown_text: str) -> tuple[dict[str, Any], str]:
    """Split Markdown into its YAML front matter, if any, and its body."""
    if len(markdown_text) > MAX_DRAFT_CHARS:
        raise ValueError(_LONG_DRAFT)
    if UNSAVABLE_RE.search(markdown_text):
        msg = "The draft has a character that Macy cannot save."
        raise ValueError(msg)
    text = re.sub(r"\r\n?", "\n", _strip_hidden_start(markdown_text)).strip()
    # Metadata can hold internal notes, so what Macy cannot read must not reach the article.
    if _OTHER_FORMAT_RE.match(text):
        raise PlainYAMLError(_OTHER_FORMAT)
    parts = YAMLHandler.FM_BOUNDARY.split(text, 2)
    if parts[0] or len(parts) < 3:
        if text.startswith("---"):
            raise PlainYAMLError(_NO_END)
        return {}, text
    _, block, body = parts
    if not block.strip():
        return {}, body.strip()
    if _EMPTY_LINE_RE.search(block.strip()):  # the closing rule can be a rule of the body
        raise PlainYAMLError(_EMPTY_LINE)
    meta = load_plain_yaml(block, name="Front matter")
    if not isinstance(meta, dict):
        raise PlainYAMLError(_NOT_A_MAP)
    return meta, body.strip()


def front_matter_source_urls(meta: dict[str, Any]) -> dict[str, str]:
    """Return the `source_urls` entries that are text, by document ID."""
    raw_map = meta.get("source_urls")
    if not isinstance(raw_map, dict):
        return {}
    if len(raw_map) > MAX_SOURCE_URLS:
        msg = f"Front matter field 'source_urls' has more than {MAX_SOURCE_URLS} entries."
        raise PlainYAMLError(msg)
    return {
        key: value.strip()
        for key, value in raw_map.items()
        if isinstance(key, str) and isinstance(value, str) and value.strip()
    }


def _front_matter_text(meta: dict[str, Any], name: str) -> str:
    value = meta.get(name)
    if value is None:
        return ""
    limit = MAX_FRONT_MATTER_FIELDS[name]
    if isinstance(value, bool) or not isinstance(value, (str, int, float, date)):
        msg = f"Front matter field '{name}' must be plain text. Put it in quotes."
        raise PlainYAMLError(msg)
    text = str(value).strip()
    if len(text) > limit:
        msg = f"Front matter field '{name}' is longer than {limit} characters."
        raise PlainYAMLError(msg)
    return text


def parse_markdown_draft(
    markdown_text: str,
    *,
    default_title: str | None = None,
) -> ContentDraft:
    """Parse Markdown with optional YAML frontmatter into a validated ContentDraft (M5-07)."""
    meta, body_md = split_front_matter(markdown_text)
    front_matter_source_urls(meta)  # the same limit for each import

    raw_title = _front_matter_text(meta, "title")
    title = raw_title or _extract_h1_title(body_md) or default_title or "Imported Draft"
    title = title[: MAX_FRONT_MATTER_FIELDS["title"]].strip()  # a heading can be longer
    raw_slug = _front_matter_text(meta, "slug")
    slug = raw_slug or _slugify_text(title)[: MAX_FRONT_MATTER_FIELDS["slug"]].strip("-")
    raw_meta_desc = _front_matter_text(meta, "meta_description")
    meta_description = raw_meta_desc or _default_meta_description(body_md, title)

    cta = (
        meta["cta"]
        if isinstance(meta.get("cta"), dict)
        else {"headline": "Saiba mais", "button_text": "Fale conosco"}
    )
    claims = meta["claims"] if isinstance(meta.get("claims"), list) else []
    faq = meta["faq"] if isinstance(meta.get("faq"), list) else []

    try:
        return ContentDraft.model_validate(
            {
                "title": title,
                "slug": slug,
                "meta_description": meta_description,
                "body_md": body_md,
                "faq": faq,
                "cta": cta,
                "claims": claims,
            }
        )
    except ValidationError as exc:
        error = exc.errors()[0]
        field = ".".join(map(str, error["loc"]))
        raise PlainYAMLError(f"Front matter field '{field}': {error['msg']}") from None
