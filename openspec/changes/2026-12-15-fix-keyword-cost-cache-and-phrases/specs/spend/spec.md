# spend Delta Specification

## ADDED Requirements

### Requirement: DataForSEO is priced per task and capped before each task
The system SHALL treat `DataForSEOKeywordProvider.Settings.unit_cost_usd` as the price of one task of at most 1,000 keywords (default US$ 0.09, the live-endpoint price) and SHALL refuse a price of `0` or less. `lookup` SHALL send one task per 1,000 terms, check the run and monthly caps with that price before each task, and record one `usage_ledger` row per task (`units` = keywords in the task, `cost_usd` = the price) (`ADR-016`).

#### Scenario: A brief's lookup is billed as one task
- **WHEN** a 5-term lookup runs with a connection and a workspace
- **THEN** `usage_ledger` holds one row with `units = 5` and `cost_usd = 0.09`
- **Tests:** `tests/test_keyword_defects.py::test_five_terms_are_billed_as_one_task`, `tests/test_keyword_defects.py::test_default_price_is_one_live_task`

#### Scenario: A price of zero is refused
- **WHEN** `unit_cost_usd` is set to `0`
- **THEN** the plugin settings fail validation
- **Tests:** `tests/test_keyword_defects.py::test_zero_price_is_refused`

#### Scenario: The run cap is checked against the task price
- **WHEN** a run has US$ 0.05 of cap left and a lookup needs one task
- **THEN** `BudgetCapReached` is raised and no request is sent
- **Tests:** `tests/test_keyword_defects.py::test_run_cap_is_checked_against_the_task_price`

#### Scenario: Each task of a large batch checks the cap first
- **WHEN** 1,001 terms need two tasks and the run cap fits one
- **THEN** the first task runs and is recorded, and `BudgetCapReached` stops the second before its request
- **Tests:** `tests/test_keyword_defects.py::test_each_task_of_a_large_batch_checks_the_cap_first`

#### Scenario: Stored per-keyword prices are moved to the task price
- **WHEN** the migration `dataforseo_task_price` runs on `keyword_provider` rows of `dataforseo` that hold the old default `0.0005` (any decimal spelling)
- **THEN** their `unit_cost_usd` becomes `0.09`; a price the owner set to another value, and other plugins, stay as they are
- **Tests:** `tests/test_keyword_defects.py::test_migration_reprices_stored_per_keyword_prices`

#### Scenario: A task that was sent and failed is still recorded
- **WHEN** a task fails with HTTP 500, a timeout or a connection error after it was sent
- **THEN** `usage_ledger` holds one row at the task price; a request refused before it was sent (`UnsafeURLError`) leaves no row
- **Tests:** `tests/test_keyword_defects.py::test_a_task_sent_and_failed_is_still_ledgered`

#### Scenario: A run of another workspace is refused
- **WHEN** `lookup` gets a `run_id` that is not in the `workspace_id`
- **THEN** it raises before any request and records nothing
- **Tests:** `tests/test_keyword_defects.py::test_a_run_of_another_workspace_is_refused_before_the_request`

#### Scenario: The monthly cap counts the task about to run
- **WHEN** the month's spend plus the task price would pass `monthly_cap_usd`
- **THEN** `MonthlyCapReached` is raised and no request is sent
- **Tests:** `tests/test_keyword_defects.py::test_monthly_cap_counts_the_task_about_to_run`

#### Scenario: A workspace cannot underprice the operator's key
- **WHEN** a workspace sets `unit_cost_usd` below US$0.09 and keeps the default `base_url`
- **THEN** the task is checked against the caps and recorded at US$0.09; a custom `base_url` keeps the stored price
- **Tests:** `tests/test_keyword_defects.py::test_default_endpoint_cannot_be_underpriced`, `tests/test_keyword_defects.py::test_an_underpriced_default_endpoint_is_ledgered_at_the_floor`
