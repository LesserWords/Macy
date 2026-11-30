# ADR-035: Configurable Theme Pool (5–30) & Two-Speed Research Depth

**Status:** Accepted · **Date:** 2026-11-30 · **Deciders:** Project Maintainer
**Related:** features F02, F07, F08, F09, F10, F12, F17, F19, F21 · ADR-002, ADR-003, ADR-004, ADR-014, ADR-016, ADR-027, ADR-029

## Context

In Macy's current editorial funnel (`v0.3.0`), discovery breadth, document scraping/extraction cost, and briefing research depth are tightly coupled and mostly hardcoded:

1. **Fixed Gate 1 shortlist size (`10` themes):** `engine/services.py:_execute_report()` and `engine/db.py:get_opportunity_report_items()` default/cap Gate 1 candidate selection at `10` items, preventing editorial operators from reviewing a wider curated pool of grounded themes (for example, `15–30` options for multi-post sprints or selective editorial filtering) or tightening to a smaller high-focus shortlist (`5`).
2. **Eager per-URL scraping & LLM extraction before Gate 1 selection:** `engine/research.py:collect()` places no pool cap or per-source cap across configured RSS/search feeds, and `process_feed_item()` immediately invokes full-article scraping (`extractor_adapter.extract`) plus `_run_llm_research_extraction()` on every fetched URL—even though operators typically approve only `1–3` themes per weekly run at Gate 1 (`ADR-002`). Scaling candidate pools to `20–30` themes under eager extraction multiplies discovery spend, latency, and anti-bot scraping failure rates roughly `3×`.
3. **Fixed evidence sweep depth during briefing:** `engine/strategy/brief.py` hardcodes secondary evidence gathering (`matching_sources[:3]`, `hits[:2]` per source, `limit=20` stored documents) with no way to choose between rapid/lightweight briefs and deep multi-source synthesis + fact extraction.
4. **Decision fatigue & budget unpredictability:** Presenting up to `30` candidate themes cleanly requires balanced multi-source sampling, pre-score duplicate/covered elimination, partial-shortlist preservation if `run_cap_usd` is reached, QOL filtering/bulk actions in the Admin UI, and dynamic cost transparency.

At the same time, widening the theme pool and tuning depth **must preserve `ADR-004` source grounding** (no LLM-invented ungrounded news to pad theme counts), **preserve `ADR-009` tenant isolation**, **avoid disruptive PostgreSQL DDL migrations**, and keep **exact backward compatibility** with existing `CampaignConfig` defaults (`10` themes, `standard` depth).

## Options considered

| Option | Discovery Cost & Latency | Source Grounding (`ADR-004`) | UX & Flexibility | Schema Impact | Fit |
|---|---|---|---|---|---|
| **A. Two-Speed Funnel in `CampaignConfig` JSONB + Lazy Hydration + Per-Theme Depth Override** (chosen) | **Optimal** — `shallow` discovery skips full article scrape/LLM extract until Gate 1 approval; round-robin + pre-score filtering caps waste | **100% preserved** — all 5–30 themes link to dated verified docs; thin feeds auto-widen `7d→14d→30d`; lazy hydration runs before brief | **High** — `5..30` theme slider + `shallow\|standard\|deep` default + per-theme depth override at Gate 1 / CLI / MCP | **None** — backward-compatible Pydantic defaults in `campaigns.config` JSONB + run config snapshot | **Best** — unlocks 30-theme selection cheaply and lets users sweep 25 themes (`shallow`) and deep-dive the 2 winners (`deep`) |
| B. Eager Full Scrape + LLM Extract on All 30 Themes | Poor — `3×–5×` latency & Haiku spend on rejected items; more paywall failures pre-Gate-1 | Preserved | Medium — slow runs hit `run_cap_usd` frequently | None | Poor |
| C. Dedicated SQL Columns + Single Fixed Pipeline Depth | Medium | Preserved | Rigid — cannot pick `shallow` discovery + `deep` brief on chosen winner | High — requires forward DDL migration & ORM updates | Poor |
| D. LLM-Generated Ungrounded Themes to Fill Requested Count | Low | **Violated** — fabricated topics risk unverified claims & broken provenance (`ADR-004`) | Medium superficially, low trustworthiness | None | Rejected |

## Decision

Implement **Option A** as a **Two-Speed Editorial Funnel**:

```mermaid
flowchart TD
    A["Phase 1: Bounded Discovery<br/>Target N = 5..30, Default Depth"] --> B["Round-Robin Source Sampling<br/>max_per_source cap + auto-widen 7d -> 14d -> 30d"]
    B --> C{"Discovery Mode"}
    C -- "shallow" --> D["RSS / Search Headline + Snippet<br/>extraction_status = snippet_only"]
    C -- "standard / deep" --> E["Full URL Extract + Haiku Fact Extract<br/>deep adds pre-score SEO volume"]
    D --> F["Pre-Score Filter<br/>Canonical URL + pg_trgm + Rejected + Sitemap Covered"]
    E --> F
    F --> G["Score Top N Candidates (budget-guarded)<br/>Commit Partial Shortlist on CapReached"]
    G --> H["Gate 1: Theme Decision UX<br/>Found X / Target N · Filter · Bulk Reject · Depth Override"]
    H -- "Approve Topic (+ optional depth override)" --> I{"Primary Doc Hydrated?"}
    I -- "No (snippet_only)" --> J["Lazy Hydration: Extract + Fact Extract<br/>Graceful snippet fallback on 404/paywall"]
    I -- "Yes" --> K["Phase 2: Depth-Parameterized Evidence Sweep"]
    J --> K
    K --> L["Brief Synthesis -> Draft Generation -> Gate 2"]
```

### 1. Backward-Compatible Contracts & Immutable Depth Profiles (`engine/contracts.py`)
- Extend `CampaignConfig` (persisted in `campaigns.config` JSONB under `schema_version = 1`):
  - `candidate_themes_count: int = Field(default=10, ge=5, le=30)` — number of candidate themes targeted for Gate 1 shortlist.
  - `research_depth: Literal["shallow", "standard", "deep"] = "standard"` — campaign default depth profile.
  - `auto_widen_window: bool = True` — automatically widen lookback window (`7d → 14d → 30d`) when verified non-duplicate candidates `< candidate_themes_count`.
  - `max_per_source: int | None = Field(default=None, ge=1, le=30)` — explicit per-source raw candidate cap; when `None`, defaults deterministically to `max(2, ceil(candidate_themes_count / max(1, min(active_sources, 5))))` so no single high-volume feed starves quieter sources.
- Define immutable `ResearchDepthProfile` (`RESEARCH_DEPTH_PROFILES` registry) decoupling **Phase 1 (Breadth Discovery)** from **Phase 2 (Post-Gate-1 Evidence Research)**:

| Depth | Phase 1 Discovery Mode | Raw Pool Cap (`raw_pool_multiplier`) | Pre-Score SEO Volume | Phase 2 Lazy Hydration | Phase 2 Evidence Sweep (`sources` / `hits` / `doc_limit`) | Phase 2 Open-Web Queries (`NewsSearchPort`) | Phase 2 Evidence Fact Extract | Est. Discovery Cost (`10` / `30` themes) | Est. Brief Cost |
|---|---|---|---|---|---|---|---|---|---|
| **`shallow`** | `snippet_only` (headline + snippet; skips full scrape & LLM extract pre-Gate-1) | `min(ceil(N * 1.5), 45)` | No | Yes (on approval) | `1` / `1` / `8` | `0` | No | `~$0.02–$0.04` / `~$0.05–$0.08` | `~$0.02` |
| **`standard`** *(default)* | `full` (Trafilatura scrape + Haiku extract) | `min(ceil(N * 1.5), 45)` | No | Yes (no-op if hydrated) | `3` / `2` / `15` | `0` | No | `~$0.06–$0.10` / `~$0.18–$0.28` | `~$0.04` |
| **`deep`** | `full` + richer pool | `min(N * 2, 60)` | Yes (`seo.keywords_for` when enabled) | Yes (no-op if hydrated) | `8` / `4` / `25` | `2` (topic-angle search) | Yes (Haiku, budget-guarded) | `~$0.12–$0.18` / `~$0.35–$0.55` | `~$0.10–$0.15` |

- **Run-Level Effective Config Snapshot:** CLI/MCP/UI per-run overrides (`--themes`, `--depth`) resolve against `CampaignConfig` defaults and persist inside the run's metadata (`runs.config` / run event payload) so `macy run-stage`, Gate 1 `Found X / Target N` status headers, and resumes read consistent effective bounds without mutating campaign settings.

### 2. Phase 1 Bounded Discovery, Fair Sampling & Pre-Score Filtering (`engine/research.py`, `engine/strategy/score.py`, `engine/services.py`)
- **Round-Robin Source Interleaving:** Fetch per active source up to `max_per_source`, interleave items round-robin across sources, and stop at `raw_pool_cap` before expensive extraction.
- **Deterministic Lookback Auto-Widening (`7d → 14d → 30d`):** If unique candidates fall below `candidate_themes_count` and `auto_widen_window=True`, automatically widen the query window step-wise and record `effective_window_days` metadata rather than inventing ungrounded themes.
- **Pre-Score Deduplication & Suppression:** Execute URL canonicalization, `pg_trgm >= 0.6` dedup, previously-rejected topic suppression, and sitemap `already_covered` classification *before* scoring LLM calls so score tokens are spent only on viable net-new candidates.
- **Partial-Shortlist Preservation on Budget Cap:** When `budget.check_run_budget` raises `CapReachedError` mid-scoring (for example, at candidate `19` of `30`), commit all already-scored themes, record a structured `cap_reached` warning on the run, and allow Gate 1 report assembly so the user never loses a full discovery run to a budget ceiling.
- **Dynamic Report Limit (`engine/services.py`, `engine/db.py`):** Replace hardcoded `limit=10` in `_execute_report()` and `get_opportunity_report_items()` with the resolved `candidate_themes_count` (`5..30`).

### 3. Phase 2 Lazy Hydration & Per-Theme Depth Override (`engine/research.py`, `engine/strategy/brief.py`, `engine/services.py`)
- **Lazy Primary-Document Hydration (`hydrate_primary_document`):** When an approved theme came from `shallow` discovery (`extraction_status == "snippet_only"`), hydrate the primary URL via `extractor_adapter.extract` + `_run_llm_research_extraction` exactly once before brief synthesis, transitioning it to `hydrated` (`ADR-004`). If the origin URL returns HTTP 404, anti-bot challenge, paywall, or timeout after Gate 1, gracefully degrade to the stored verified RSS/search snippet and attach a non-fatal `hydration_fallback=True` warning instead of blocking brief creation.
- **Depth-Parameterized Briefing & Per-Theme Override:** Parameterize `_sync_evidence_sources()`, `_search_source_for_evidence()`, and `_gather_evidence_documents()` from `ResearchDepthProfile`, honoring an optional per-theme `research_depth` override at Gate 1 / `macy brief` / `macy_get_editorial_brief` without mutating the parent campaign's default config. Enforce prompt document truncation/ranking caps and `budget.check_run_budget` before every `deep` evidence fact-extraction LLM call.

### 4. Quality-of-Life (QOL) UX Across Admin UI, CLI, MCP & Stateless Mode
- **Admin UI Campaign Settings (`app.py`):** Slider `Candidate themes per run (5–30)`, selector `Default research depth`, `Auto-widen lookback window` toggle, dynamic Monthly Cost Estimator reflecting both `N` and `depth`, and a visible cost-warning callout whenever `N >= 20` and `research_depth == "deep"`.
- **Admin UI Gate 1 Opportunity Shortlist (`app.py`):** Clear `Found X / Target N themes` progress header (with `Auto-widened to 14d/30d` or `Partial shortlist — run budget cap reached` badges), filter pills (`All`, `Recommended`, `Already Covered`, `Approved`, `Rejected`), `Hide already covered` toggle, compact/expandable cards suitable for `30` items, per-theme **Research Depth** dropdown next to **Approve & Brief**, and **Bulk Reject Remaining / Selected**. Translated across `pt-BR` and `en-US` Babel catalogs.
- **CLI & MCP Parity:** `macy run-week --themes <5..30> --depth <shallow|standard|deep>`, `macy brief <topic_id> --depth <shallow|standard|deep>`, `macy_research_topic(max_themes=..., research_depth=...)`, `macy_list_topics_awaiting_approval(limit=...)`, and `macy_get_editorial_brief(topic_id=..., research_depth=...)` across `ServiceStoreAdapter`, `--mock`, and `--stateless` modes.

## Consequences

- **Positive:**
  - Operators gain full control over shortlist size (`5..30`) and research rigor (`shallow | standard | deep`).
  - Combining `shallow` discovery (`N=20–30`) with per-theme `deep` briefing (`1–3` winners) delivers broad editorial choice at lower cost than eager `10`-theme scraping.
  - Zero PostgreSQL schema migration required; existing rows seamlessly default to `candidate_themes_count=10, research_depth="standard"`.
- **Negative / Trade-offs:**
  - Setting both `candidate_themes_count=30` and `research_depth="deep"` increases weekly run duration and API spend (`~$0.35–$0.55` discovery + `$0.10–$0.15` per brief), mitigated by UI cost warnings and partial-shortlist preservation on `CapReachedError`.
  - Under `shallow` discovery, scoring sees headline + snippet rather than full article body, slightly reducing topical nuance on clickbait headlines—mitigated by per-source round-robin fairness and lazy full hydration upon Gate 1 approval.
- **Neutral:**
  - `max_per_source` and `auto_widen_window` introduce transparent run metadata fields recorded alongside `runs.config` / run events.

## Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Cost or `run_cap_usd` overrun on `30 × deep` | High | Medium | Dynamic monthly cost estimator + UI warning (`N >= 20` & `deep`); pre-score duplicate filtering; `budget.check_run_budget` before scoring and `deep` evidence extraction; preserve partial shortlist on `CapReachedError` |
| URL becomes 404/paywalled between `shallow` discovery & Gate 1 approval | Medium | Medium | `hydrate_primary_document()` catches HTTP/extraction errors and degrades cleanly to stored verified RSS/search snippet + `hydration_fallback=True` badge rather than failing brief synthesis |
| Single high-volume RSS feed dominates all `30` theme slots | High | High | Deterministic round-robin interleaving across sources + `max_per_source` cap (`None` auto-computes fair share across active sources) |
| Thin feeds return fewer than requested `N` themes | Medium | Low | Preserve strict `ADR-004` source grounding (never invent topics); deterministic lookback auto-widening (`7d → 14d → 30d`) + honest `Found X / Target N` UI badge |
| Decision fatigue scrolling `30` heavy cards in Gate 1 UI | High | Medium | Compact/expandable cards, status/covered filters, `Hide already covered` toggle, recommended badge, and one-click bulk reject |
| Prompt context overflow in `deep` brief with `25` evidence docs | Medium | Medium | Rank by recency/relevance, cap excerpts/facts per document, and truncate cleanly while always preserving primary source citations (`ADR-004`) |
| Legacy `campaigns.config` JSONB rows or stateless `--stateless` runs break | Low | High | Pydantic v2 optional fields with exact `v0.3.0` defaults (`10`, `"standard"`, `True`, `None`) + explicit parity tests across DB, `--mock`, and `--stateless` |

## Revisit when
- Operators routinely curate pools larger than `30` themes per workspace sprint (justifying asynchronous paginated Gate 1 queues or semantic topic clustering before scoring), or
- Semantic deduplication via `pgvector` embeddings replaces `pg_trgm` title matching across multi-language feeds.

## Action items
- [ ] `M12-01` — Config contracts, `ResearchDepthProfile`, bounded round-robin discovery, auto-widening, pre-score filter, dynamic report limit, and partial-cap shortlist resilience (`docs/plans/M12.md#m12-01`).
- [ ] `M12-02` — Lazy primary-document hydration with snippet fallback, depth-parameterized evidence sweep (`shallow`/`standard`/`deep`), per-theme depth override, and dynamic monthly cost estimator (`docs/plans/M12.md#m12-02`).
- [ ] `M12-03` — QOL Admin UI controls & shortlist UX, CLI (`--themes`, `--depth`), MCP & `--stateless` parity, `pt-BR`/`en-US` translations, offline E2E journey, and documentation sweep (`docs/plans/M12.md#m12-03`).
