# research Specification

## Purpose
Collects, extracts, canonicalizes, and deduplicates research documents and observations across feeds and site searches.

## Requirements

### Requirement: Document collection and structured extraction
The system SHALL poll feeds and site searches within the run window, canonicalize URLs, honour `robots.txt`, extract dates and language, and generate structured `ResearchRecord` rows with failure isolation and trigram near-duplicate deduplication (`similarity >= 0.6` within 14 days).

#### Scenario: Canonical URL deduplication
- **WHEN** a page is fetched during collection
- **THEN** it is stored once per canonical URL in `documents` with `fetch_status`, `content_hash`, and the detected `lang` (`pt` or `en`), and subsequent references to the same canonical URL reuse the document row

#### Scenario: Trigram near-duplicate title detection
- **WHEN** two research records have title similarity meeting or exceeding the `0.6` trigram threshold within the 14-day window
- **THEN** the later record is marked `status = 'duplicate'` with `duplicate_of` pointing to the earlier non-duplicate record

#### Scenario: Missing publication date sets unverified status and caps confidence
- **WHEN** no publication date can be extracted from feed metadata or article metadata
- **THEN** `date_status` is set to `unverified` and the record's confidence is capped at `"medium"`

#### Scenario: Extraction failure or paywall does not abort the run
- **WHEN** extraction fails or the page is paywalled
- **THEN** `documents.fetch_status` records `extraction_failed` or `paywalled` (or `research_records.status` records `failed` on LLM extraction failure) and the run continues processing remaining items

#### Scenario: LLM extraction produces valid ResearchRecord with schema_version
- **WHEN** the LLM extraction step runs on an extracted document
- **THEN** a valid `ResearchRecord` payload (facts, entities, summary, source_type, verification_status) is stored in `research_records` with `schema_version` and `status = 'extracted'`

#### Scenario: Robots.txt disallow prevents fetching
- **WHEN** `robots.txt` for a target domain disallows fetching a URL
- **THEN** the page is not fetched and `fetch_status` is recorded as `blocked`

#### Scenario: Site search queries NewsSearch scoped to source domain
- **WHEN** a run's research stage executes
- **THEN** each enabled `feed` source is polled via `FeedSourcePort` and each enabled `site_search` source is queried through `NewsSearchPort` scoped to its `domain` for the run window

#### Scenario: Brave news search maps locale and records unit cost in usage ledger
- **WHEN** the `brave` `NewsSearch` plugin executes a domain-scoped or open search
- **THEN** it maps supported locales (`pt-BR`, `en-US`) to Brave parameters (raising `UnsupportedLocale` for unmapped locales) and records its unit cost in `usage_ledger`

### Requirement: Zero-key Google News RSS search plugin
The system SHALL provide a `gnews_rss` plugin implementing `NewsSearchPort` registered under `macy.news_search`, executing topic and `site:<domain>` queries via `safe_http` + `defusedxml` across `pt-BR`/`BR` and `en-US`/`US` with zero external API keys (`ADR-031`, `F22 AC7`).

#### Scenario: Google News RSS plugin performs domain-scoped search and rejects unsupported locales
- **WHEN** `gnews_rss` searches for `site:example.com` with `locale="pt-BR"` and `market="BR"`
- **THEN** it returns parsed `ResearchRecord` items at `$0` spend, and raises `UnsupportedLocale` when invoked with an unmapped locale such as `fr-FR`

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
