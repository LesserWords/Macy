# research Delta Specification

## ADDED Requirements

### Requirement: TinySearch news search plugin
The system SHALL provide a `tinyfish` plugin implementing `NewsSearchPort` and registered under `macy.news_search`.
- It SHALL query TinySearch over `safe_http`, authenticated by the `X-API-Key` header.
- It SHALL map `pt-BR`/`BR` and `en-US`/`US` to TinySearch `location` and `language`, and send `domain` as `include_domains` and `since` as `after_date`.
- It SHALL record one `usage_ledger` unit per request at the configured `unit_cost_usd` (`ADR-005`, `ADR-016`).

#### Scenario: Domain-scoped search returns research records
- **WHEN** `tinyfish` searches with `domain="sebrae.com.br"`, `locale="pt-BR"` and `market="BR"`
- **THEN** the request carries `include_domains=sebrae.com.br`, `location=BR` and `language=pt`
- **AND** each result becomes a `ResearchRecord` with `headline` from `title`, `summary` from `snippet` and a canonical URL
- **AND** one `usage_ledger` row is written with `vendor="tinyfish"`
- **Tests:** `tests/test_tinyfish.py::test_site_search_maps_params_records_and_ledger`, `tests/test_tinyfish.py::test_open_search_uses_news_and_english_locale`

#### Scenario: Unsupported locale is refused
- **WHEN** `tinyfish` is called with `locale="fr-FR"`
- **THEN** it raises `UnsupportedLocale` without calling the API
- **Tests:** `tests/test_tinyfish.py::test_unsupported_locale_makes_no_request`

#### Scenario: Exhausted free allowance is reported, not retried
- **WHEN** TinySearch answers `429` with `details.reason="free_allowance_exhausted"`
- **THEN** the plugin makes no retry and raises an error naming the daily allowance
- **AND** the key never appears in the error, logs or events
- **Tests:** `tests/test_tinyfish.py::test_errors_are_mapped_without_retry_or_secret`, `tests/test_tinyfish.py::test_transient_errors_retry_once`

#### Scenario: Missing or invalid key fails the health check
- **WHEN** Test connection runs with an empty key, or TinySearch answers `401`
- **THEN** `healthcheck()` fails with a message naming the missing or invalid key
- **Tests:** `tests/test_tinyfish.py::test_healthcheck_requires_key`, `tests/test_tinyfish.py::test_errors_are_mapped_without_retry_or_secret`

### Requirement: TinyFetch extractor plugin
The system SHALL provide a `tinyfish_fetch` plugin implementing `ExtractorPort` and registered under `macy.extractor`.
- It SHALL return a `ResearchRecord` built from TinyFetch markdown output.
- It SHALL return a status record whose `raw.fetch_status` names the TinyFetch per-URL error code when the URL appears in `errors[]`.

#### Scenario: Page main text is extracted
- **WHEN** `tinyfish_fetch` extracts a reachable article URL
- **THEN** the record carries the page `title`, the markdown `text` as body, and `published_date` resolved through `resolve_date_status`
- **Tests:** `tests/test_tinyfish.py::test_fetch_maps_markdown_to_record`

#### Scenario: Blocked page is reported
- **WHEN** TinyFetch returns HTTP `200` with the URL in `errors[]` as `bot_blocked`
- **THEN** the plugin returns a record with `raw.fetch_status="bot_blocked"` and no extracted text
- **Tests:** `tests/test_tinyfish.py::test_fetch_per_url_error_becomes_status_record`, `tests/test_tinyfish.py::test_fetch_account_errors_raise`

#### Scenario: robots.txt disallows the page
- **WHEN** `respect_robots_txt` is on and the site's `robots.txt` disallows the URL
- **THEN** the plugin returns a record with `raw.fetch_status="blocked"` and makes no TinyFetch call
- **Tests:** `tests/test_tinyfish.py::test_fetch_respects_robots_txt`

#### Scenario: Given HTML is parsed locally
- **WHEN** `extract` receives `html`
- **THEN** the plugin parses it with `trafilatura` and makes no TinyFetch call
- **Tests:** `tests/test_tinyfish.py::test_fetch_with_given_html_parses_locally`
