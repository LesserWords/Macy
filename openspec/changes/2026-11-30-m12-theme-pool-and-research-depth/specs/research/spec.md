# research Delta Specification

## ADDED Requirements

### Requirement: Two-speed discovery extraction controlled by research depth
The system SHALL resolve a `ResearchDepthProfile` for Phase 1 discovery so `shallow` runs store verified RSS or news-search headlines, canonical URLs, dates, and snippets (`extraction_status="snippet_only"`) without invoking full-article HTML scraping or per-item LLM extraction before Gate 1, whereas `standard` and `deep` run full article extraction within bounded raw pool caps.

#### Scenario: Shallow discovery skips full-article scraping and LLM fact extraction pre-Gate-1
- **WHEN** `collect()` executes for a run resolved with `research_depth="shallow"`
- **THEN** candidate documents are persisted with `extraction_status="snippet_only"` and verified origin URL/snippet metadata, and `extractor_adapter.extract` and `_run_llm_research_extraction` are called zero times during Phase 1

### Requirement: Fair round-robin multi-source sampling and per-source caps
The system SHALL interleave collected feed and search items round-robin across active workspace sources and enforce `max_per_source` (or an automatic balanced default when `None`) up to the depth profile's `raw_pool_cap` so a single high-volume feed cannot monopolize a `5–30` theme shortlist.

#### Scenario: Noisy feed does not crowd out quieter active sources
- **WHEN** one active RSS feed returns 40 candidate articles while three quieter active sources return 5 articles each for `candidate_themes_count=12`
- **THEN** `collect()` samples round-robin up to each source's `max_per_source` cap so all four active sources are represented in the bounded raw pool before finishing

### Requirement: Deterministic lookback window auto-widening for thin feeds
When non-duplicate verified candidate count falls below `candidate_themes_count` and `auto_widen_window` is `True`, the system SHALL expand lookback windows step-wise (`7 -> 14 -> 30` days) and record `effective_window_days`, never fabricating ungrounded topics to pad the shortlist.

#### Scenario: Thin feed widens lookback window from 7 to 14 or 30 days automatically
- **WHEN** a 7-day collection yields 4 verified non-duplicate items for a target of `15` themes and `auto_widen_window` is `True`
- **THEN** `collect()` expands retrieval across `14` and up to `30` days until at least `15` verified items are found or sources exhaust, recording `effective_window_days` without inventing ungrounded items

#### Scenario: Auto-widening disabled stops cleanly at configured window
- **WHEN** `auto_widen_window` is `False` and a 7-day collection returns fewer than `candidate_themes_count` items
- **THEN** `collect()` keeps only the 7-day verified items (`Found X / Target N`) without widening further

### Requirement: Idempotent lazy primary-document hydration with graceful fallback
When an approved topic's primary document has `extraction_status="snippet_only"`, the system SHALL execute `hydrate_primary_document()` once prior to briefing to extract full text and verified facts (`extraction_status="hydrated"`), and SHALL gracefully degrade to the stored verified snippet with a non-fatal `hydration_fallback=True` warning if the origin URL fails (HTTP 404, paywall, or timeout).

#### Scenario: Approved shallow document is hydrated idempotently before brief synthesis
- **WHEN** an approved `snippet_only` topic proceeds to briefing and the origin URL resolves cleanly
- **THEN** `hydrate_primary_document()` runs extraction once, updates status to `hydrated`, and skips re-extraction on subsequent calls for the same document

#### Scenario: Unavailable or paywalled URL degrades cleanly to snippet without blocking brief
- **WHEN** `hydrate_primary_document()` encounters HTTP 404, 403/paywall, or a network timeout at approval time
- **THEN** it records `hydration_fallback=True` metadata on the document/brief result and allows briefing to proceed using the verified snippet provenance stored during discovery
