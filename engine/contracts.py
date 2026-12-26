"""Domain contracts and Pydantic models for the Content Engine (PRD §5.3, DATA-MODEL)."""

import math
import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationInfo,
    WithJsonSchema,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema

# A `scheduled` default stored before #331 reads as `draft`, never `live`.
PublishDefaultMode = Annotated[
    Literal["draft", "live"], BeforeValidator(lambda v: "draft" if v == "scheduled" else v)
]


class ScoringWeights(BaseModel):
    """Scoring weights per criterion summing to 100."""

    novelty: int = Field(default=30, ge=0, le=100)
    audience_fit: int = Field(default=20, ge=0, le=100)
    brand_fit: int = Field(default=20, ge=0, le=100)
    competitor_gap: int = Field(default=15, ge=0, le=100)
    trend: int = Field(default=10, ge=0, le=100)
    urgency: int = Field(default=5, ge=0, le=100)

    @property
    def total(self) -> int:
        return (
            self.novelty
            + self.audience_fit
            + self.brand_fit
            + self.competitor_gap
            + self.trend
            + self.urgency
        )

    @model_validator(mode="after")
    def validate_total(self) -> Self:
        if self.total != 100:
            msg = f"Weights must sum to 100 (got {self.total})"
            raise ValueError(msg)
        return self


ResearchDepth = Literal["shallow", "standard", "deep"]


@dataclass(frozen=True)
class ResearchDepthProfile:
    """Immutable discovery and briefing resource profile per research depth (ADR-035)."""

    depth: ResearchDepth
    discovery_extract_mode: Literal["snippet_only", "full"]
    raw_pool_multiplier: float
    raw_pool_max: int
    pre_score_seo_volume: bool
    hydrate_primary_on_approve: bool
    evidence_max_sources: int
    evidence_hits_per_source: int
    evidence_doc_limit: int
    open_web_queries: int
    extract_evidence_facts: bool

    def raw_pool_cap(self, candidate_themes_count: int) -> int:
        """Compute bounded raw item pool cap for Phase 1 discovery."""
        bounded_n = max(5, min(30, candidate_themes_count))
        return min(math.ceil(bounded_n * self.raw_pool_multiplier), self.raw_pool_max)


RESEARCH_DEPTH_PROFILES: dict[ResearchDepth, ResearchDepthProfile] = {
    "shallow": ResearchDepthProfile(
        depth="shallow",
        discovery_extract_mode="snippet_only",
        raw_pool_multiplier=1.5,
        raw_pool_max=45,
        pre_score_seo_volume=False,
        hydrate_primary_on_approve=True,
        evidence_max_sources=1,
        evidence_hits_per_source=1,
        evidence_doc_limit=8,
        open_web_queries=0,
        extract_evidence_facts=False,
    ),
    "standard": ResearchDepthProfile(
        depth="standard",
        discovery_extract_mode="full",
        raw_pool_multiplier=1.5,
        raw_pool_max=45,
        pre_score_seo_volume=False,
        hydrate_primary_on_approve=True,
        evidence_max_sources=3,
        evidence_hits_per_source=2,
        evidence_doc_limit=15,
        open_web_queries=0,
        extract_evidence_facts=False,
    ),
    "deep": ResearchDepthProfile(
        depth="deep",
        discovery_extract_mode="full",
        raw_pool_multiplier=2.0,
        raw_pool_max=60,
        pre_score_seo_volume=True,
        hydrate_primary_on_approve=True,
        evidence_max_sources=8,
        evidence_hits_per_source=4,
        evidence_doc_limit=25,
        open_web_queries=2,
        extract_evidence_facts=True,
    ),
}


def resolve_research_profile(depth: str | None) -> ResearchDepthProfile:
    """Resolve a ResearchDepthProfile by depth name, raising ValueError on unknown names."""
    if depth is None:
        return RESEARCH_DEPTH_PROFILES["standard"]
    normalized = str(depth).strip().lower()
    for key, profile in RESEARCH_DEPTH_PROFILES.items():
        if key == normalized:
            return profile
    msg = f"Invalid research_depth '{depth}': expected shallow, standard, or deep"
    raise ValueError(msg)


def compute_max_per_source(
    candidate_themes_count: int,
    active_source_count: int,
    explicit_max: int | None = None,
) -> int:
    """Compute fair-share per-source collection ceiling for multi-source round-robin sampling."""
    bounded_n = max(5, min(30, candidate_themes_count))
    if explicit_max is not None:
        return max(1, min(30, explicit_max))
    divisor = max(1, min(active_source_count, 5))
    return min(bounded_n, max(2, math.ceil(bounded_n / divisor)))


class CampaignConfig(BaseModel):
    """Campaign strategy and configuration contract."""

    schema_version: int = 1
    goal: str = "authority"
    scoring_weights: ScoringWeights = Field(default_factory=ScoringWeights)
    cta_intensity_limits: dict[str, str] = Field(
        default_factory=lambda: {"TOFU": "low", "MOFU": "medium", "BOFU": "high"}
    )
    pillars: list[str] = Field(default_factory=list)
    candidate_themes_count: int = Field(default=10, ge=5, le=30)
    research_depth: ResearchDepth = "standard"
    auto_widen_window: bool = True
    image_briefs: bool = True
    max_per_source: int | None = Field(default=None, ge=1, le=30)

    @field_validator("cta_intensity_limits", mode="before")
    @staticmethod
    def validate_cta_intensity_limits(value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        # Older configs may hold any case ({"tofu": "Low"}); quality checks always normalised it.
        value = {
            str(stage).strip().upper(): level.strip().lower() if isinstance(level, str) else level
            for stage, level in value.items()
        }
        bad = {
            stage: level
            for stage, level in value.items()
            if stage not in ("TOFU", "MOFU", "BOFU") or level not in ("low", "medium", "high")
        }
        if bad:
            msg = f"cta_intensity_limits expects TOFU/MOFU/BOFU set to low/medium/high, got {bad}"
            raise ValueError(msg)
        return value


def image_briefs_enabled(campaign_config: CampaignConfig | Mapping[str, Any] | None) -> bool:
    """Return the campaign `image_briefs` switch (default true, M18-06 S7)."""
    if isinstance(campaign_config, CampaignConfig):
        return campaign_config.image_briefs
    return (
        not isinstance(campaign_config, Mapping) or campaign_config.get("image_briefs") is not False
    )


class BrandProfile(BaseModel):
    """Brand voice, positioning and rules contract."""

    schema_version: int = Field(default=1, ge=-(2**63), le=2**63 - 1)  # a bigint column
    brand_name: str | None = None
    target_persona: str | None = None
    canonical_domain: str | None = None
    voice: str
    positioning: str
    capabilities: list[str] = Field(default_factory=list)
    prohibited_claims: list[str] = Field(default_factory=list)
    prohibited_phrases: list[str] = Field(default_factory=list)
    cta_rules: list[str] = Field(default_factory=list)

    @field_validator("brand_name", "target_persona", "canonical_domain")
    @staticmethod
    def validate_optional_text(value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            msg = f"Field '{info.field_name}' must not be blank when provided"
            raise ValueError(msg)
        return cleaned

    @field_validator("voice", "positioning")
    @staticmethod
    def validate_non_empty_text(value: str, info: ValidationInfo) -> str:
        cleaned = value.strip()
        if not cleaned:
            msg = f"Field '{info.field_name}' must not be empty"
            raise ValueError(msg)
        return cleaned

    @field_validator("capabilities", "prohibited_claims", "prohibited_phrases", "cta_rules")
    @staticmethod
    def validate_list_entries(items: list[str], info: ValidationInfo) -> list[str]:
        cleaned_items: list[str] = []
        for position, item in enumerate(items, 1):
            stripped = item.strip()
            if not stripped:
                msg = f"Field '{info.field_name}' must not contain empty entries"
                raise ValueError(msg)
            if info.field_name == "prohibited_phrases":
                try:
                    re.compile(stripped)
                except (re.error, OverflowError, RecursionError) as e:
                    # The text of `e` can quote the phrase.
                    msg = f"Entry {position} of prohibited_phrases is not a valid regex"
                    raise ValueError(msg) from e
            cleaned_items.append(stripped)
        return cleaned_items


# documents.fetch_status of a text that a caller supplied: Macy did not fetch it (#296).
NOT_FETCHED = "not_fetched"
# The statuses whose stored text a brief or a draft may cite.
CITABLE_FETCH_STATUSES = ("ok", NOT_FETCHED)
# The Gate 2 warning about such a source. It never changes a verdict or a route.
UNCHECKED_SOURCES_CRITERION = "sources_checked_by_macy"


class ResearchRecord(BaseModel):
    """Document observation from collection stage."""

    schema_version: int = 1
    headline: str
    source: str
    url: str
    canonical_url: str | None = None
    published_at: datetime | None = None
    event_date: date | None = None
    summary: str
    facts: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    source_type: str = "news"
    verification_status: str = "unverified"
    raw: dict[str, Any] | None = None


class SubScore(BaseModel):
    """Criterion sub-score with rationale."""

    score: float = Field(ge=0.0, le=10.0)
    evidence: str
    is_estimate: bool = False

    @field_validator("score", mode="before")
    @classmethod
    def normalize_score(cls, v: Any) -> float:
        val = float(v)
        if 10.0 < val <= 100.0:
            return round(val / 10.0, 2)
        return val


def _parse_funnel_stage(v: Any) -> str | None:
    """Normalize valid funnel stage tokens or return None."""
    if isinstance(v, str):
        cleaned = v.strip().lower()
        if cleaned in ("tofu", "mofu", "bofu"):
            return cleaned
    return None


class Opportunity(BaseModel):
    """Scored content opportunity candidate."""

    schema_version: int = 1
    title: str
    angle: str
    funnel_stage: str
    confidence: float | str = Field(default=0.8)
    novelty: SubScore
    audience_fit: SubScore
    brand_fit: SubScore
    competitor_gap: SubScore
    trend: SubScore
    urgency: SubScore
    weighted_total: float = Field(default=0.0, ge=0.0, le=100.0)

    @property
    def confidence_level(self) -> str:
        if isinstance(self.confidence, str):
            cleaned = self.confidence.strip().lower()
            if cleaned in ("low", "medium", "high"):
                return cleaned
        try:
            val = float(self.confidence)
            if val >= 0.7:
                return "high"
            if val >= 0.4:
                return "medium"
            return "low"
        except (ValueError, TypeError):
            return "medium"

    @field_validator("funnel_stage", mode="before")
    @classmethod
    def validate_funnel_stage(cls, v: Any) -> str:
        return _parse_funnel_stage(v) or "mofu"

    def compute_weighted_total(self, weights: ScoringWeights | None = None) -> float:
        w = weights or ScoringWeights()
        total = (
            self.novelty.score * w.novelty
            + self.audience_fit.score * w.audience_fit
            + self.brand_fit.score * w.brand_fit
            + self.competitor_gap.score * w.competitor_gap
            + self.trend.score * w.trend
            + self.urgency.score * w.urgency
        ) / 10.0
        self.weighted_total = round(min(100.0, max(0.0, total)), 2)
        return self.weighted_total


def _validate_document_uuid(value: str | uuid.UUID) -> str | uuid.UUID:
    """Require a UUID so LLM citations of source names fail validation and trigger a retry."""
    try:
        uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError) as exc:
        msg = (
            "source_id must be a valid document UUID copied from evidence_documents[].id, "
            "not a source name or title"
        )
        raise ValueError(msg) from exc
    return value


class RequiredFact(BaseModel):
    """Fact requirement from research evidence."""

    fact: str
    source_id: str | uuid.UUID

    @field_validator("source_id")
    @classmethod
    def _require_uuid_source(cls, value: str | uuid.UUID) -> str | uuid.UUID:
        return _validate_document_uuid(value)


ImagePurpose = Literal["hero", "inline", "diagram", "social"]
IMAGE_MARKER_RE = re.compile(r"<!--\s*macy:image\s+(\S+?)\s*-->")
MARKED_IMAGE_PURPOSES = ("inline", "diagram")
IMAGE_SLOT_ID_RE = re.compile(r"^[a-z0-9-]{1,32}$")


class ImageIdea(BaseModel):
    """Brief-level image suggestion for one outline section (M18-06 S7, ADR-048)."""

    section: str
    purpose: ImagePurpose
    idea: str


class ImageSlot(BaseModel):
    """Draft image placeholder (M18-06 S7, ADR-048).

    The anchor is derived, not stored: an inline or diagram slot sits at the
    `<!-- macy:image <id> -->` marker in body_md, the hero at the top, and a
    social slot has no marker. `id` and `aspect_ratio` stay plain strings so one
    bad model value fails a non-critical check, not the whole draft. The delivered image
    URL is left out of the model schema and set only by `update_image_slot` (ADR-048 §6).
    """

    id: str
    purpose: ImagePurpose
    prompt: str
    alt_text: str = ""
    aspect_ratio: str = "16:9"
    style_notes: str = ""
    asset_url: SkipJsonSchema[str | None] = None


class ImagePromptProposal(BaseModel):
    """Send to AI `image_prompt` answer: a new prompt for one image slot (M18-06 S8c, ADR-048)."""

    prompt: str = Field(min_length=1, max_length=4_000)


class ImageSlotLimits(BaseModel):
    """Format-pack bounds for the number of image slots in a draft."""

    min: int = Field(ge=0)
    max: int = Field(ge=0)
    require_hero: bool = True


class EditorialBrief(BaseModel):
    """Editorial brief approved for writing."""

    schema_version: int = 1
    brand_profile_id: uuid.UUID | None = None
    brand_version: int = 1
    topic: str
    target_audience: str
    primary_keyword: str
    secondary_keywords: list[str] = Field(default_factory=list)
    format: str = "blog"
    funnel_stage: str | None = None
    angle: str
    outline: list[str] = Field(default_factory=list)
    required_facts: list[RequiredFact] = Field(default_factory=list)
    cta_goal: str
    image_ideas: list[ImageIdea] = Field(default_factory=list)

    @field_validator("funnel_stage", mode="before")
    @classmethod
    def _normalize_brief_funnel_stage(cls, v: Any) -> str | None:
        return _parse_funnel_stage(v)


# The kinds that `draft_claims` accepts. An empty kind was always stored as `analysis`.
# The model still gets a plain string in its answer schema, as the prompts were tested.
ClaimKind = Annotated[
    Literal["fact", "analysis", "recommendation"],
    BeforeValidator(lambda v: v.strip().lower() or "analysis" if isinstance(v, str) else v),
    WithJsonSchema({"type": "string"}),
]


class DraftClaim(BaseModel):
    """Atomic claim with provenance tracing."""

    text: str
    kind: ClaimKind = "analysis"
    source_id: str | uuid.UUID | None = None

    @model_validator(mode="after")
    def validate_fact_source(self) -> Self:
        if self.kind == "fact" and not self.source_id:
            msg = "Facts must have a source_id for provenance"
            raise ValueError(msg)
        if self.kind == "fact":
            _validate_document_uuid(str(self.source_id))
        return self


class _DictAccessModel(BaseModel):
    """Pydantic model that keeps dict-style read access for legacy consumers."""

    def get(self, key: str, default: Any = None) -> Any:
        value = getattr(self, key, None) if key in type(self).model_fields else None
        return value if value else default

    def items(self) -> list[tuple[str, Any]]:
        return [(k, v) for k, v in self.model_dump().items() if v]

    def values(self) -> list[Any]:
        return [v for _, v in self.items()]


def _rename_legacy_keys(raw: Any, aliases: dict[str, str]) -> Any:
    return (
        {
            aliases.get(str(k), str(k)): v
            for k, v in raw.items()
            if aliases.get(str(k), str(k)) not in raw or str(k) == aliases.get(str(k), str(k))
        }
        if isinstance(raw, dict)
        else raw
    )


class FAQItem(_DictAccessModel):
    """One FAQ entry with explicit properties (keeps strict JSON schema non-empty)."""

    question: str
    answer: str

    @model_validator(mode="before")
    @classmethod
    def _coerce_legacy(cls, raw: Any) -> Any:
        return _rename_legacy_keys(raw, {"q": "question", "a": "answer"})


class DraftCTA(_DictAccessModel):
    """Call-to-action block with explicit properties."""

    headline: str = ""
    body: str = ""
    button_text: str = ""
    url: str = ""
    intensity: str = ""

    @model_validator(mode="before")
    @classmethod
    def _coerce_legacy(cls, raw: Any) -> Any:
        return _rename_legacy_keys(
            raw,
            {
                "text": "body",
                "goal": "body",
                "title": "headline",
                "button": "button_text",
                "action": "button_text",
            },
        )


MAX_DRAFT_CHARS = 200_000  # the Markdown text of a draft, with its front matter


class ContentDraft(BaseModel):
    """Generated article draft with claims and metadata."""

    schema_version: int = 1
    title: str
    meta_description: str
    slug: str
    body_md: str
    faq: list[FAQItem] = Field(default_factory=list)
    cta: DraftCTA = Field(default_factory=DraftCTA)
    claims: list[DraftClaim] = Field(default_factory=list)
    image_slots: list[ImageSlot] = Field(default_factory=list)


# A Send to AI answer. Macy keeps its text fields only, so a wrong claim does not fail a paid
# answer. The title and the docstring keep the answer schema equal to that of `ContentDraft`.
# The answer that the usage ledger logs holds no claims.
class DraftTextAnswer(ContentDraft):
    """Generated article draft with claims and metadata."""

    model_config = ConfigDict(title="ContentDraft")

    @field_validator("claims", mode="before")
    @classmethod
    def _drop_claims(cls, _value: Any) -> list[Any]:
        return []


class Finding(BaseModel):
    """Quality finding pointing to a responsible module."""

    criterion: str
    severity: str  # critical, major, minor
    detail: str
    responsible_module: str  # research, brief, write
    quote: str | None = None  # passage as the reader sees it, no Markdown (M18-06, ADR-048)


class QualityReport(BaseModel):
    """Evaluation verdict with findings."""

    schema_version: int = 1
    verdict: str  # PASS, REVISION, REJECT
    findings: list[Finding] = Field(default_factory=list)
    score: float | None = None


class ReviewReport(BaseModel):
    """Editorial review verdict, routed findings and non-blocking human-input notes (M18-02)."""

    schema_version: int = 1
    verdict: str  # PASS, REVISION, REJECT
    findings: list[Finding] = Field(default_factory=list)
    human_input_notes: list[str] = Field(default_factory=list)


class PublishError(RuntimeError):
    """Raised when publishing to a destination fails or returns invalid contract data."""


class PublishRequest(BaseModel):
    """Request payload sent to Publisher port."""

    schema_version: int = 1
    draft_id: uuid.UUID
    draft: ContentDraft
    locale: str
    destination: str
    mode: str = "draft"  # draft, live
    scheduled_at: datetime | None = None
    schema_json_ld: dict[str, Any] | list[dict[str, Any]] | None = None

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, value: str) -> str:
        norm = value.strip().lower()
        if norm not in ("draft", "live"):
            msg = f"Unsupported publish mode '{value}'"
            raise ValueError(msg)
        return norm


class PublishedContent(BaseModel):
    """Response returned by Publisher port."""

    schema_version: int = 1
    destination: str
    external_id: str
    url: str | None = None
    status: str = "published"  # published, scheduled, draft, failed
    published_at: datetime | None = None
    raw: dict[str, Any] | None = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        norm = value.strip().lower()
        if norm not in ("published", "scheduled", "draft", "failed"):
            msg = f"Unsupported PublishedContent status '{value}'"
            raise ValueError(msg)
        return norm


class KeywordData(BaseModel):
    """Keyword metrics contract from SEO port."""

    schema_version: int = 1
    keyword: str
    search_volume: int = 0
    difficulty: float = 0.0
    cpc_usd: float = 0.0
    intent: str = "informational"
    is_estimate: bool = False
    related_queries: list[str] = Field(default_factory=list)
    # Plugin that made the row: "gsc", "autocomplete" or "dataforseo" (ADR-049). None before #195.
    source: str | None = None
    # False for a placeholder made after a failed lookup: returned once, never cached.
    cacheable: bool = Field(default=True, exclude=True)


AuditCategory = Literal[
    "onpage",
    "performance",
    "usability",
    "security",
    "links",
    "social",
    "ai",
]
AuditStatus = Literal["pass", "warning", "error", "info"]


class AuditCheckResult(BaseModel):
    """Single deterministic or optional-adapter audit finding for a URL."""

    check: str
    category: AuditCategory
    status: AuditStatus
    score: float = Field(ge=0.0, le=1.0)
    detail: str
    recommendation: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CategoryScore(BaseModel):
    """Normalized score summary for one audit category."""

    category: AuditCategory
    weight: int = Field(ge=0)
    score: float = Field(ge=0.0, le=100.0)
    passed: int = 0
    warnings: int = 0
    errors: int = 0
    info: int = 0


class CrawlConfig(BaseModel):
    """Bounded crawl configuration parameterized by workspace plan tier (ADR-028)."""

    plan: Literal["free", "paid"] = "free"
    max_pages: int | None = Field(default=None, ge=1)
    paid_max_pages: int = Field(default=50, ge=1, le=200)
    hard_cap: int = Field(default=200, ge=1, le=200)
    max_bytes: int = Field(default=3_000_000, ge=1024)
    external_link_cap: int = Field(default=100, ge=0, le=500)
    concurrency: int = Field(default=2, ge=1, le=8)
    axe_enabled: bool = False
    psi_enabled: bool = False

    @property
    def effective_max_pages(self) -> int:
        """Resolve effective crawl page ceiling respecting plan and hard cap 200."""
        plan_cap = self.paid_max_pages if self.plan == "paid" else 20
        plan_cap = min(plan_cap, self.hard_cap)
        if self.max_pages is None:
            return plan_cap
        return min(self.max_pages, plan_cap, self.hard_cap)


class PageAuditReport(BaseModel):
    """Complete single-URL SEO and GEO audit report."""

    schema_version: int = 1
    url: str
    final_url: str | None = None
    status_code: int
    title: str | None = None
    meta_description: str | None = None
    ttfb_ms: float = 0.0
    byte_weight: int = 0
    word_count: int = 0
    overall_score: float = Field(ge=0.0, le=100.0)
    grade: str
    categories: dict[AuditCategory, CategoryScore]
    checks: list[AuditCheckResult]
    recommendations: list[str]
    internal_links: list[str] = Field(default_factory=list)
    external_links: list[str] = Field(default_factory=list)
    json_ld_types: list[str] = Field(default_factory=list)
    audited_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SiteAuditReport(BaseModel):
    """Aggregated site-wide bounded crawl and multipage SEO audit report."""

    schema_version: int = 1
    start_url: str
    pages_crawled: int
    max_pages: int
    overall_score: float = Field(ge=0.0, le=100.0)
    grade: str
    pages: list[PageAuditReport]
    broken_internal_links: list[dict[str, Any]] = Field(default_factory=list)
    broken_external_links: list[dict[str, Any]] = Field(default_factory=list)
    redirect_chains: list[dict[str, Any]] = Field(default_factory=list)
    duplicate_titles: dict[str, list[str]] = Field(default_factory=dict)
    duplicate_meta_descriptions: dict[str, list[str]] = Field(default_factory=dict)
    orphan_pages: list[str] = Field(default_factory=list)
    crawled_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


WorkspaceRole = Literal["admin", "editor", "viewer"]
VALID_WORKSPACE_ROLES: frozenset[str] = frozenset({"admin", "editor", "viewer"})


def normalize_workspace_role(role: str) -> WorkspaceRole:
    """Normalize raw membership role ('owner' -> 'admin') and validate against RBAC roles."""
    cleaned = role.strip().lower()
    if cleaned == "owner":
        return "admin"
    if cleaned in VALID_WORKSPACE_ROLES:
        return cleaned  # type: ignore[return-value]
    msg = f"Invalid workspace role: '{role}'. Expected one of: admin, editor, viewer."
    raise ValueError(msg)
