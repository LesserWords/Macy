# keywords Delta Specification

## ADDED Requirements

### Requirement: Keyword cache is keyed by the provider that answered
The system SHALL store and read the 30-day `keyword_cache` under the plugin name of the provider in use (`seo.provider_name_for`: plugin name, `fake`, or the lowercased class name for an unregistered class). When no provider is configured, the brief SHALL read cached `dataforseo` volumes. Estimates from one provider SHALL NOT be served as another provider's data.

#### Scenario: Autocomplete results are cached under autocomplete
- **WHEN** a brief runs with `keyword_provider = autocomplete`
- **THEN** its `keyword_cache` rows have `provider = autocomplete` and none has `provider = dataforseo`
- **Tests:** `tests/test_keyword_defects.py::test_brief_caches_autocomplete_under_autocomplete`

#### Scenario: DataForSEO results stay under dataforseo
- **WHEN** a brief runs with `keyword_provider = dataforseo`
- **THEN** its `keyword_cache` rows have `provider = dataforseo`
- **Tests:** `tests/test_keyword_defects.py::test_brief_caches_dataforseo_under_dataforseo`

#### Scenario: No provider configured serves cached DataForSEO volumes
- **WHEN** no `keyword_provider` is configured and a seed term has a fresh `dataforseo` cache row
- **THEN** the brief serves that row, and a cold term is an estimate with volume `0`
- **Tests:** `tests/test_brief.py::test_brief_keyword_cold_cache_and_warm_cache_without_provider`

#### Scenario: A failing provider serves its own cache
- **WHEN** the configured provider fails for a cold term and a warm term has a fresh row under that provider
- **THEN** the brief serves the warm row from that provider's cache, never the `dataforseo` row for the same term, and the cold term is an estimate
- **Tests:** `tests/test_keyword_defects.py::test_failing_provider_serves_its_own_cache_not_dataforseo`

#### Scenario: Estimates cached under dataforseo before the fix are dropped
- **WHEN** the migration `dataforseo_task_price` runs
- **THEN** every `keyword_cache` row with `provider = dataforseo` and `is_estimate = true` is deleted, and real rows and rows of other providers stay
- **Tests:** `tests/test_keyword_defects.py::test_migration_drops_estimates_cached_under_dataforseo`

### Requirement: KeywordData carries provider phrases
`KeywordData` SHALL have `related_queries` (list of strings, default empty). The brief prompt input SHALL include it, and `prompts/brief.md` SHALL tell the LLM to prefer its wording.

#### Scenario: Phrases reach the brief
- **WHEN** `autocomplete` looks up a term and the cache serves a later lookup
- **THEN** the returned rows and the brief's stored keywords keep the suggested phrases
- **Tests:** `tests/test_keyword_defects.py::test_phrases_survive_the_cache_and_reach_the_brief`

#### Scenario: Phrases are in the brief prompt input
- **WHEN** a brief runs with `autocomplete` and a term has suggested phrases
- **THEN** the input sent to the LLM holds `related_queries` with those phrases
- **Tests:** `tests/test_keyword_defects.py::test_brief_prompt_input_carries_the_phrases`

## MODIFIED Requirements

### Requirement: Zero-key autocomplete keyword estimator plugin
The system SHALL provide an `autocomplete` plugin implementing `KeywordProviderPort` registered under `macy.keyword_provider`, retrieving autocomplete keyword suggestions via `safe_http`, respecting the 30-day `keyword_cache` and `UnsupportedLocale`, and marking all returned `KeywordData` rows with `is_estimate=True` (`ADR-031`, `F22 AC7`). Each row SHALL carry the suggested phrases in `related_queries`. Its volume and difficulty are heuristics from the suggestion count and are never exact.

#### Scenario: Autocomplete provider marks unbacked keyword suggestions as estimates
- **WHEN** `autocomplete` looks up terms for `pt-BR`/`BR` without paid keyword volume metrics
- **THEN** it returns `KeywordData` rows with `is_estimate=True` and the suggested phrases in `related_queries`, while caching results for 30 days
- **Tests:** `tests/test_keyword_defects.py::test_autocomplete_returns_the_suggested_phrases`
