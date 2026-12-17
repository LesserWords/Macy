# Design

**Change:** `2026-11-30-m12-theme-pool-and-research-depth` · See [proposal.md](proposal.md) and [ADR-035](../../../../docs/adr/ADR-035-configurable-theme-pool-and-research-depth.md).

## Context

Today Macy's discovery-to-brief flow combines:
- Hardcoded Gate 1 report size (`limit=10` in `engine/services.py:_execute_report` and `engine/db.py:get_opportunity_report_items`).
- Eager full-HTML extraction (`extractor_adapter.extract`) + Haiku fact extraction (`_run_llm_research_extraction`) inside `engine/research.py:process_feed_item()` for every candidate URL, with no per-source cap or raw pool ceiling in `collect()`.
- Fixed brief evidence collection in `engine/strategy/brief.py` (`matching_sources[:3]`, `hits[:2]`, `limit=20`).

This prevents operators from reviewing `5–30` grounded candidate themes before drafting, makes wide pools (`20–30` themes) unnecessarily slow and expensive, and gives no depth knob between lightweight and deep briefs.

## Goals / Non-Goals

**Goals:**
- Support configurable `candidate_themes_count` (`5..30`, default `10`) and `research_depth` (`shallow | standard | deep`, default `"standard"`) in `CampaignConfig` JSONB with zero breaking SQL schema migrations.
- Decouple Phase 1 breadth (`5..30` themes) from Phase 2 evidence depth via `ResearchDepthProfile` and lazy primary-document hydration.
- Guarantee balanced multi-source coverage (round-robin + `max_per_source`), deterministic window widening (`7d -> 14d -> 30d`), pre-score duplicate elimination, partial-shortlist survival on `CapReachedError`, and per-theme depth overrides at Gate 1 / CLI / MCP.
- Deliver QOL ergonomics in Admin UI (`Found X / Target N`, status filters, hide covered, compact cards, bulk reject, cost warnings) in both `pt-BR` and `en-US`, alongside CLI/MCP/stateless parity.

**Non-Goals:**
- Adding relational columns to `campaigns` or `documents` tables.
- Generating synthetic ungrounded themes when configured sources return fewer than `candidate_themes_count` items.
- Changing scoring weight validation rules (`sum == 100`) or weekly approval caps (`articles_per_week`).

## Decisions

### Decision 1: `CampaignConfig` JSONB Extensions + `ResearchDepthProfile` Registry (`M12-01`)
- Add Pydantic fields on `CampaignConfig` (`engine/contracts.py`):
  - `candidate_themes_count: int = Field(default=10, ge=5, le=30)`
  - `research_depth: Literal["shallow", "standard", "deep"] = "standard"`
  - `auto_widen_window: bool = True`
  - `max_per_source: int | None = Field(default=None, ge=1, le=30)`
- Define `ResearchDepthProfile` & `RESEARCH_DEPTH_PROFILES`:
  - `shallow`: `discovery_extract_mode="snippet_only"`, `raw_pool_multiplier=1.5` (cap `min(ceil(N * 1.5), 45)`), `pre_score_seo_volume=False`, `evidence_max_sources=1`, `evidence_hits_per_source=1`, `evidence_doc_limit=8`, `open_web_queries=0`, `extract_evidence_facts=False`.
  - `standard`: `discovery_extract_mode="full"`, `raw_pool_multiplier=1.5` (cap `min(ceil(N * 1.5), 45)`), `pre_score_seo_volume=False`, `evidence_max_sources=3`, `evidence_hits_per_source=2`, `evidence_doc_limit=15`, `open_web_queries=0`, `extract_evidence_facts=False`.
  - `deep`: `discovery_extract_mode="full"`, `raw_pool_multiplier=2.0` (cap `min(N * 2, 60)`), `pre_score_seo_volume=True`, `evidence_max_sources=8`, `evidence_hits_per_source=4`, `evidence_doc_limit=25`, `open_web_queries=2`, `extract_evidence_facts=True`.
- Store resolved run parameters (`candidate_themes_count`, `research_depth`, `auto_widen_window`, `max_per_source`) inside the run's config/event snapshot so `run-stage`, UI reporting, and resume read deterministic values without mutating campaign defaults.

### Decision 2: Bounded Phase 1 Sampling, Pre-Score Filter & Partial-Cap Commit (`M12-01`)
- In `engine/research.py:collect()`:
  - Sample active sources round-robin with per-source ceiling `max_per_source` (auto-calculated from `candidate_themes_count` and active source count when `None`) up to `raw_pool_cap`.
  - If verified non-duplicate items `< candidate_themes_count` and `auto_widen_window=True`, iterate `window_days` sequentially across `[7, 14, 30]` and record `effective_window_days`.
  - In `shallow` mode, store title, canonical URL, published timestamp, and snippet with `extraction_status="snippet_only"` and skip `extractor_adapter.extract` / `_run_llm_research_extraction`.
- In `engine/strategy/score.py`:
  - Run canonical URL dedup, `pg_trgm >= 0.6` dedup, previously rejected cluster checks, and sitemap `already_covered` tagging prior to scoring LLM calls, limiting scored queue size to `candidate_themes_count`.
  - When `pre_score_seo_volume=True` (`deep`), batch-fetch `seo.keywords_for` volume hints prior to scoring (graceful fallback to `is_estimate=True` on adapter absence/error).
  - Wrap scoring iteration so a mid-run `CapReachedError` preserves all scored opportunities committed so far and tags run metadata (`partial_shortlist=True`), enabling Gate 1 review.

### Decision 3: Phase 2 Lazy Hydration & Per-Theme Depth Override (`M12-02`)
- Add `hydrate_primary_document(document_id)` invoked before briefing when an approved document has `extraction_status="snippet_only"`.
  - Runs `extractor_adapter.extract` + `_run_llm_research_extraction` once (`hydrated`), idempotent if already hydrated.
  - Catches HTTP `404`/`403`/timeout/extraction errors and degrades to stored RSS/search snippet while setting `hydration_fallback=True` metadata for UI/MCP transparency (`ADR-004`).
- Parameterize `engine/strategy/brief.py` evidence helpers using `resolve_research_profile(override_depth or run_depth or campaign.research_depth)`.
  - `deep` executes optional `open_web_queries` via `NewsSearchPort`, extracts facts from newly fetched evidence docs under `budget.check_run_budget` checks before every LLM call, and enforces deterministic document/excerpt truncation limits so primary citations always remain intact.
- Update `services.estimate_monthly_cost()` to incorporate `candidate_themes_count` and `research_depth`.

### Decision 4: Multi-Surface QOL Parity (`M12-03`)
- **Admin UI (`app.py` + Babel `.po`/`.mo`):** Campaign Settings exposes slider (`5..30`), depth selector, `auto_widen_window`, dynamic monthly cost estimate, and `N >= 20` + `deep` spend warning. Gate 1 displays `Found X / Target N` plus `Auto-widened` / `Partial shortlist` badges, status filters, `Hide already covered`, compact expandable cards, per-theme depth override selector, and `Bulk Reject`.
- **CLI & MCP (`engine/cli.py`, `engine/mcp/`):** Add `--themes` and `--depth` flags to `run-week` / `brief` (including `--stateless`), and expose `max_themes` / `research_depth` parameters across `macy_research_topic`, `macy_list_topics_awaiting_approval`, and `macy_get_editorial_brief` (`ServiceStoreAdapter`, `--mock`, `--stateless`).

## Risks / Trade-offs

- **Spend spike on `30 × deep`:** Mitigated via pre-score filtering, cost-warning banner in Campaign Settings, per-theme depth override allowing `shallow` discovery + `deep` brief, `budget.check_run_budget` checks, and partial-shortlist survival.
- **Origin URL goes offline after `shallow` discovery:** Mitigated cleanly by snippet fallback (`hydration_fallback=True`) instead of aborting approval.
- **Noisy RSS feed crowding:** Mitigated deterministically by round-robin interleaving and `max_per_source`.
- **Large 30-card Gate 1 UI clutter / large brief prompts:** Mitigated by compact filterable shortlist UX + bulk reject and bounded evidence excerpt truncation.

## Open Questions

- None blocking implementation; default multiplier constants (`1.5×`, `2.0×`) live inside `RESEARCH_DEPTH_PROFILES` and are tuned solely through `engine/contracts.py` if pilot telemetry warrants adjustment.
