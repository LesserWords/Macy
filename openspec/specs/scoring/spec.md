# scoring Specification

## Purpose
Scores research records against campaign strategy and audience needs to produce ranked opportunity reports.

## Requirements

### Requirement: Opportunity scoring and report generation
The system SHALL score research records across criteria, compute weighted totals using campaign weights, and rank recommendations.

#### Scenario: Code-computed weighted total score
- **WHEN** scoring evaluates a verified record
- **THEN** sub-scores are generated with evidence and weighted total is computed deterministically in code

#### Scenario: Weekly report recommendations capped by volume
- **WHEN** opportunity report is compiled for a run
- **THEN** top N recommendations matching weekly article volume (minimum 3) are highlighted and awaiting approval event is emitted

#### Scenario: Weekly report presentation and date integrity
- **WHEN** the weekly report is rendered for a completed run
- **THEN** it displays the top 10 opportunities with original URL, publication date, summary, angle, funnel stage, total score, and confidence, and records with unverified date status are never displayed as verified

#### Scenario: Already covered check flags similar past publications
- **WHEN** an opportunity title has trigram similarity >= 0.60 against an existing publication in the same workspace
- **THEN** `already_covered` is flagged `true` in the weekly report item

### Requirement: Opportunity scoring with criteria evidence and code-computed totals
The system SHALL evaluate non-duplicate research records against campaign objectives and audience needs, generating 6 criteria sub-scores (0–10) with evidence, and deterministically computing a weighted total score (0–100) in code using campaign weights.

#### Scenario: Code computes weighted total from sub-scores
- **WHEN** the scoring stage evaluates a verified research record
- **THEN** each criterion receives a score and evidence, and the total score is computed in code as $\sum(\text{score} \times \text{weight}) \times 10 / 100$ bounded between 0 and 100

#### Scenario: SEO potential flagged as estimate when keyword data is absent
- **WHEN** opportunity scoring evaluates a topic without keyword provider data
- **THEN** the SEO potential criterion is flagged `is_estimate = true` and never formatted as an exact search volume count

#### Scenario: Regression cases 1 through 5 land in expected priority bands
- **WHEN** regression fixtures 1 through 5 are evaluated against the score rubric
- **THEN** each opportunity lands within its predefined priority band (high, medium, low)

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

### Requirement: Deep pre-score keyword lookups use the cache, ledger and caps
Under `research_depth="deep"`, pre-score keyword lookups SHALL go through `seo.keywords_for` with the run's connection, workspace and run. A paid lookup SHALL be cached for 30 days, recorded in `usage_ledger`, and checked against the run and monthly caps. A reached cap SHALL leave the run `blocked` and keep the partial shortlist. A trend score SHALL be flagged `is_estimate` when its keyword row is an estimate.

#### Scenario: Pre-score tasks are ledgered, then served from the cache
- **WHEN** two records are pre-scored with `dataforseo`, then a second run pre-scores the same headlines
- **THEN** the first run records two tasks and the second run sends no request and adds no row
- **Tests:** `tests/test_keyword_defects.py::test_deep_prescore_is_ledgered_and_cached`

#### Scenario: Pre-score stops at the run cap
- **WHEN** the run cap fits one task and two records need one each
- **THEN** one task runs, the run is `blocked`, and no second request is sent
- **Tests:** `tests/test_keyword_defects.py::test_deep_prescore_stops_at_the_run_cap`

#### Scenario: An estimated volume keeps the trend score flagged
- **WHEN** the keyword row has a volume above `0` and `is_estimate=True`
- **THEN** `scores.trend.is_estimate` is `true`
- **Tests:** `tests/test_keyword_defects.py::test_estimated_volume_keeps_the_trend_score_flagged`

#### Scenario: A database error in pre-score is not swallowed
- **WHEN** the pre-score keyword lookup raises a `psycopg` error
- **THEN** `score_run` raises it instead of scoring on a broken transaction
- **Tests:** `tests/test_keyword_defects.py::test_database_errors_in_prescore_are_not_swallowed`
