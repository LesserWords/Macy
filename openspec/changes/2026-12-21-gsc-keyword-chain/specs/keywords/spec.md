# keywords Delta Specification

## ADDED Requirements

### Requirement: Search Console keyword provider
The system SHALL provide a `gsc` plugin implementing `KeywordProviderPort` under `macy.keyword_provider`. It holds no secret and reads the workspace's own `analytics_source` integration, only while the workspace has the `route-monitors` capability on (`ADR-049`, `ADR-042`). It reports Search Console impressions as `search_volume`, never as an estimate, and leaves `difficulty` and `cpc_usd` at `0`.

#### Scenario: Impressions of the matching queries are the volume
- **WHEN** Search Console returns three queries that contain the term
- **THEN** `search_volume` is the sum of their impressions, `is_estimate` is false, `source` is `gsc`, `difficulty` and `cpc_usd` are `0.0`
- **AND** `related_queries` lists the top queries by impressions, cleaned and bounded like autocomplete phrases
- **Tests:** `tests/test_gsc_keywords.py::test_gsc_row_sums_the_impressions_of_the_matching_queries`, `tests/test_gsc_keywords.py::test_gsc_related_queries_are_clean_and_bounded`, `tests/test_gsc_keywords.py::test_gsc_intent_follows_the_matching_queries`

#### Scenario: The request filters by query and country over 28 days
- **WHEN** the provider looks up a term for `pt-BR`/`br` or `en-US`/`us`
- **THEN** the Search Analytics request covers exactly 28 days, from 27 days ago through today, and filters `query` contains the term and `country` equals `bra` or `usa`
- **Tests:** `tests/test_gsc_keywords.py::test_gsc_request_filters_by_query_and_country_over_28_days`, `tests/test_gsc_keywords.py::test_gsc_country_follows_the_market`

#### Scenario: A term the site has no data for is an estimate with no volume
- **WHEN** Search Console returns no rows for a term
- **THEN** the row has `search_volume = 0` and `is_estimate = true`
- **Tests:** `tests/test_gsc_keywords.py::test_gsc_term_without_rows_is_an_estimate_with_no_volume`

#### Scenario: Missing or failing Search Console access means no data
- **WHEN** the workspace has no `analytics_source`, it is not `gsc`, it holds no credentials, the `route-monitors` capability is off, the token exchange fails, or Search Analytics answers with an error status such as 403, 429 or 503
- **THEN** every term has no data and the rows are not cached
- **AND** no Search Analytics request is made when access is missing, unconfigured or switched off
- **Tests:** `tests/test_gsc_keywords.py::test_gsc_without_an_analytics_source_has_no_data`, `tests/test_gsc_keywords.py::test_gsc_with_another_analytics_plugin_has_no_data`, `tests/test_gsc_keywords.py::test_gsc_auth_failure_has_no_data_and_is_not_cached`, `tests/test_gsc_keywords.py::test_gsc_row_without_credentials_has_no_data_and_is_not_cached`, `tests/test_gsc_keywords.py::test_gsc_failed_query_has_no_data_and_is_not_cached`, `tests/test_gsc_keywords.py::test_gsc_with_route_monitors_off_has_no_data`

#### Scenario: Unmapped locale is refused
- **WHEN** the provider looks up a term for `fr-FR` or for `pt-BR` with market `us`
- **THEN** `UnsupportedLocale` is raised
- **Tests:** `tests/test_gsc_keywords.py::test_gsc_unmapped_locale_is_refused`

### Requirement: Keyword provider chain
The system SHALL provide a `chain` plugin implementing `KeywordProviderPort` under `macy.keyword_provider`. It tries the providers in `providers` in order (default `gsc`, `autocomplete`, `dataforseo`), asking each only for terms left without data, and passes `conn`, `workspace_id`, `run_id` and `stage` on (`ADR-049`). Budget errors, `UnsupportedLocale` and `IntegrationMisconfigured` propagate; `ValueError`, `SafeHTTPError`, `OSError` and `GSCAuthError` pass the terms on.

#### Scenario: A term without Search Console data falls through to autocomplete
- **WHEN** Search Console has data for one term and none for another
- **THEN** the first row has `source = "gsc"` and the second `source = "autocomplete"`, and autocomplete is asked only for the second term
- **Tests:** `tests/test_keyword_chain.py::test_chain_term_without_gsc_data_falls_through_to_autocomplete`, `tests/test_keyword_chain.py::test_chain_stops_at_gsc_when_every_term_has_data`, `tests/test_keyword_chain.py::test_chain_follows_the_configured_order`

#### Scenario: DataForSEO is skipped without chain credentials
- **WHEN** the chain's `dataforseo_login` or `dataforseo_password` (a secret) is empty
- **THEN** no DataForSEO request is made, even when operator environment keys exist, and the last step's row is returned
- **Tests:** `tests/test_keyword_chain.py::test_chain_skips_dataforseo_without_both_credentials`

#### Scenario: DataForSEO keeps its ledger and caps inside the chain
- **WHEN** the chain has credentials and a term has no data from the earlier steps
- **THEN** one DataForSEO task is sent with the chain's credentials and one `usage_ledger` row is recorded
- **AND** a run cap that the task would pass raises `BudgetCapReached` before any request
- **Tests:** `tests/test_keyword_chain.py::test_chain_uses_dataforseo_with_its_own_credentials_and_ledgers_the_task`, `tests/test_keyword_chain.py::test_chain_dataforseo_step_still_stops_at_the_run_cap`, `tests/test_keyword_chain.py::test_chain_reads_its_dataforseo_secret_from_the_saved_integration`

#### Scenario: A failing step hands its terms to the next step
- **WHEN** autocomplete fails and the DataForSEO step has credentials
- **THEN** the DataForSEO row answers the term
- **AND** a term with no data after the last step gets that step's own row
- **AND** a term still without data after a step failed gets an uncached row, so nothing is cached while a step is down
- **AND** a term answered after an earlier step failed or gave an uncached row is not cached, so the earlier step is asked again next time
- **AND** a term for which every step was skipped or failed is an uncached estimate with volume `0`
- **AND** the failed step is logged once by its name and error class, never the error message
- **Tests:** `tests/test_keyword_chain.py::test_chain_step_error_sends_its_terms_to_the_next_step`, `tests/test_keyword_chain.py::test_chain_logs_a_failed_step_without_its_message`, `tests/test_keyword_chain.py::test_chain_logs_a_failing_search_console_step`, `tests/test_keyword_chain.py::test_chain_answer_after_a_failed_step_is_not_cached`, `tests/test_keyword_chain.py::test_chain_without_any_working_step_returns_an_uncached_estimate`, `tests/test_keyword_chain.py::test_chain_open_rows_are_not_cached_when_a_later_step_failed`

#### Scenario: An unsupported locale is raised, not swallowed
- **WHEN** the chain looks up a term for `fr-FR`
- **THEN** `UnsupportedLocale` is raised
- **AND** an `IntegrationMisconfigured` from a step is raised, so a refused endpoint fails the run (`ADR-031`)
- **Tests:** `tests/test_keyword_chain.py::test_chain_raises_an_unsupported_locale`, `tests/test_keyword_chain.py::test_chain_raises_a_misconfigured_step`

#### Scenario: The gsc step obeys the route-monitors capability
- **WHEN** the workspace has the `route-monitors` capability off
- **THEN** the gsc step has no data for any term and the chain falls through to the next step
- **AND** with `route-monitors` off or no Search Console integration, the later step's answer is cached under the chain key
- **Tests:** `tests/test_keyword_chain.py::test_chain_with_route_monitors_off_falls_through_to_autocomplete`, `tests/test_keyword_chain.py::test_chain_without_search_console_access_still_caches_the_later_answer`

#### Scenario: The provider list is checked
- **WHEN** `providers` names `chain`, a plugin that is not a `keyword_provider`, a repeat or nothing
- **THEN** the settings are refused
- **Tests:** `tests/test_keyword_chain.py::test_chain_settings_hold_a_checked_provider_list`

#### Scenario: Studio edits the provider list as a list
- **WHEN** Connected Apps shows the `chain` app
- **THEN** `providers` is a list input (add, edit, remove items), and saving stores a real list
- **Tests:** `tests/test_keyword_chain.py::test_chain_providers_are_a_list_setting_that_round_trips_through_save_integration`, `web/src/__tests__/ConnectedApps.test.tsx`

### Requirement: Keyword rows name their source
The system SHALL set `KeywordData.source` to `gsc`, `autocomplete` or `dataforseo` in the plugin that makes the row. The value SHALL survive the 30-day cache and reach the stored brief keywords, the brief prompt input and the pre-score lookup.

#### Scenario: Source survives the cache and reaches the brief and the scorer
- **WHEN** a keyword row is made, cached, read again, stored in a brief or returned to the scorer
- **THEN** `source` keeps the plugin name
- **Tests:** `tests/test_keyword_chain.py::test_autocomplete_and_dataforseo_rows_carry_their_source`, `tests/test_keyword_chain.py::test_source_survives_the_keyword_cache`, `tests/test_keyword_chain.py::test_brief_stores_the_source_of_each_keyword`, `tests/test_keyword_chain.py::test_prescore_lookup_returns_the_source`, `tests/test_keyword_chain.py::test_offline_brief_keywords_carry_a_source`, `tests/test_keyword_chain.py::test_brief_with_the_chain_stores_the_source_per_term`

### Requirement: Search Console rows are cached per workspace
The system SHALL cache rows from `gsc` and `chain` under `<plugin>@<hash>`, where the hash covers the workspace id, the Search Console site and, for `chain`, the provider list and whether the DataForSEO step is on (both chain credentials set). Without a workspace these providers SHALL NOT read or write the shared `keyword_cache`.

#### Scenario: Workspace B never gets workspace A's Search Console rows
- **WHEN** workspace A caches impressions for a term and workspace B looks up the same term
- **THEN** B gets no data, and every cached row of the term is under a `gsc@` or `chain@` key
- **Tests:** `tests/test_keyword_chain.py::test_workspace_b_never_gets_workspace_a_search_console_rows`

#### Scenario: Adding DataForSEO credentials changes the chain cache key
- **WHEN** the same workspace runs a chain without and then with both DataForSEO credentials
- **THEN** the rows are cached under two different keys
- **Tests:** `tests/test_keyword_chain.py::test_chain_cache_key_follows_the_dataforseo_step_being_on_or_off`

#### Scenario: No workspace means no shared cache
- **WHEN** a `gsc` or `chain` provider runs without a workspace and the shared `gsc` or `chain` key holds a row
- **THEN** the row is not served and nothing is written
- **Tests:** `tests/test_keyword_chain.py::test_search_console_provider_without_a_workspace_skips_the_shared_cache`, `tests/test_keyword_chain.py::test_workspace_without_search_console_caches_nothing`

### Requirement: Studio lists the brief keywords with their source
The Studio brief panel SHALL list each stored keyword with its source and a label that matches the number: `impressions (28 days)` for `gsc`, `estimate` for an estimate and `search volume` otherwise.

#### Scenario: Brief panel shows the keyword rows
- **WHEN** a brief has keyword rows from `gsc`, `autocomplete` and `dataforseo`
- **THEN** the panel shows one row each with source and labelled number, and no table when the brief has no keywords
- **Tests:** `tests/test_keyword_chain.py::test_brief_for_idea_returns_the_keyword_sources`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_brief_panel`, `web/src/__tests__/BriefPanel.test.tsx`
