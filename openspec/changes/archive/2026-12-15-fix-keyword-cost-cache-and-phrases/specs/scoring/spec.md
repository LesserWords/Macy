# scoring Delta Specification

## ADDED Requirements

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
