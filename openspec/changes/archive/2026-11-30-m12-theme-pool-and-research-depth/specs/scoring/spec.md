# scoring Delta Specification

## ADDED Requirements

### Requirement: Pre-score duplicate and already-covered filtering
Before invoking LLM topic scoring, the system SHALL apply URL canonicalization, `pg_trgm >= 0.6` cluster deduplication, previously rejected story suppression, and sitemap `already_covered` tagging so scoring calls only process net-new viable candidates up to the resolved `candidate_themes_count` (`5..30`).

#### Scenario: Already-covered and previously rejected candidates are filtered prior to LLM scoring
- **WHEN** 25 raw items include 5 URLs matching sitemap coverage or previously declined clusters for a target of 15 scored themes
- **THEN** the pre-score filter eliminates/tags those covered or rejected items first and skips spending scoring LLM calls on them

### Requirement: Dynamic Gate 1 theme pool limit and deep SEO volume enrichment
The system SHALL generate Gate 1 opportunity reports using the resolved `candidate_themes_count` (`5..30`) instead of a hardcoded limit of `10`, and under `research_depth="deep"` SHALL enrich candidate keywords via `seo.keywords_for` prior to scoring (falling back to `is_estimate=True` when the SEO adapter is disabled or fails).

#### Scenario: Gate 1 report exposes up to 30 ranked candidate themes when configured
- **WHEN** a run completes with `candidate_themes_count=25` and 25 distinct verified candidates exist
- **THEN** `services._execute_report()` and `db.get_opportunity_report_items()` store and return all `25` ranked candidates

#### Scenario: Deep discovery fetches real SEO volume pre-score or falls back cleanly
- **WHEN** scoring executes under `research_depth="deep"` with an enabled SEO port (or with an unavailable port)
- **THEN** enabled runs populate real `trend` volume via `seo.keywords_for` before ranking, and unavailable/failing ports fall back to `is_estimate=True` without failing scoring

### Requirement: Partial-shortlist preservation on budget cap reached
If `budget.check_run_budget` raises `CapReachedError` while scoring a candidate pool, the system SHALL retain all already-scored candidate themes committed prior to the cap, mark the run with a `partial_shortlist=True` warning, and emit the Gate 1 shortlist rather than discarding completed discovery work.

#### Scenario: Mid-scoring budget exhaustion still yields reviewable Gate 1 shortlist
- **WHEN** `run_cap_usd` is exceeded on candidate 12 of a 25-theme scoring run
- **THEN** candidates `1..11` remain saved in `opportunities`, the run emits a partial-shortlist warning event, and Gate 1 presents the `11 / 25` reviewable shortlist cleanly
